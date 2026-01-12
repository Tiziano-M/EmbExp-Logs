#!/usr/bin/env python3

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), "../lib"))

import argparse
import logging

import logsdb as ldb
import logslist
import program
import experiment

from itertools import groupby
from operator import itemgetter
import statistics
import datetime
import re

# parse arguments
parser = argparse.ArgumentParser()
parser.add_argument("-db",          "--db_file",              help="path to the database file")
parser.add_argument("-ln",          "--listname",             help="name of program list")
parser.add_argument("-pid",         "--prog_id",              help="program id")
parser.add_argument("-hr",          "--hide_result",          help="hide synthesis result", action="store_true")
parser.add_argument("-stat",        "--statistics",           help="display synthesis statistics", action="store_true")
parser.add_argument("-full_stat",   "--full_statistics",      help="display full synthesis statistics", action="store_true")
parser.add_argument("-t",           "--time",                 help="display synthesis time", action="store_true")
parser.add_argument("-pt",          "--prog_time",            help="display time per program", action="store_true")
parser.add_argument("-m",           "--metrics",              help="synthesis metrics", action="store_true")
parser.add_argument("-ed",          "--eval_data",            help="display synthesis evaluation data", action="store_true")
parser.add_argument("-et",          "--eval_time",            help="display synthesis evaluation time", action="store_true")
parser.add_argument("-rout",        "--rkt_output",           help="display synthesis racket/rosette output", action="store_true")
parser.add_argument("-d",           "--debug",                help="debug synthesis output", action="store_true")
parser.add_argument("-pid_s",       "--prog_id_start",        help="start program id", type=int, default=None)
parser.add_argument("-pid_e",       "--prog_id_end",          help="end program id", type=int, default=None)
parser.add_argument("-x",           "--print-extra",          help="print extra info", action="store_true")
parser.add_argument("-xd",          "--print-debug",          help="print extra debug info", action="store_true")
parser.add_argument("-c",           "--check",                help="enable extra consistency checks", action="store_true")
parser.add_argument("-v",           "--verbose",              help="increase output verbosity", action="store_true")
args = parser.parse_args()

# set log level
if args.verbose:
    logging.basicConfig(stream=sys.stderr, level=logging.DEBUG)
else:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

listname = args.listname
prog_id = args.prog_id

if not (listname != None or prog_id != None): 
    raise Exception("either listname or prog_id must be set")

if listname != None and prog_id != None:
    raise Exception("only one, either listname or prog_id should be set")

#db_file = os.path.join("data", "logs.db")
print("opening db...")
print()
db = ldb.LogsDB(db_file=args.db_file, read_only=True)
db.connect()

# collect progams
if listname != None:
    progs = logslist.LogsList._get_by_name(db, "prog", listname).get_entries()
else:
    progs = [(0, program.Program(db, int(prog_id)))]


def total_length(lst):
    return sum(len(sublist) for sublist in lst)

def count_non_empty_lists(nested_list):
    return sum(1 for sublist in nested_list if sublist)

def get_non_empty_sublists(nested_list):
    return [sublist for sublist in nested_list if sublist]

def mean_of_nested_list_str(nested_list):
    all_elements = [float(x) for sublist in nested_list for x in sublist]
    return statistics.mean(all_elements) if all_elements else 0

def safe_mean(data):
    values = list(data)
    return statistics.mean(values) if values else 0

def safe_divide(numerator, denominator):
    try:
        return round(numerator / denominator, 2)
    except ZeroDivisionError:
        return 0

def remove_prefix(text, prefix):
    if text.startswith(prefix):
        return text[len(prefix):]
    else:
        raise ValueError(f"{prefix} not in: {text}")

def parse_metrics(metrics_line):
    metrics_str = metrics_line.split("|")
    metrics = {"TP": None, "TN": None, "FP": None, "FN": None}

    for i, metric in enumerate(metrics, start=1):
        metric_str = metrics_str[i].split("=")

        assert metric_str[0].strip() == metric, f"Expected {metric}, but got {metric_str[0].strip()}"
        metrics[metric] = int(metric_str[1].strip())

    return metrics

def check_metrics(name, synth_precision, synth_soundness, metrics):
    p = safe_divide(metrics["TP"], (metrics["TP"]+metrics["FP"]))
    s = safe_divide(metrics["TN"], (metrics["TN"]+metrics["FN"]))

    current_p = next((ps for ps in synth_precision if ps[1] == name), None)

    assert current_p is not None, f"No record found with name '{name}'"
    if current_p[2] == "nan":
        assert p == 0, (f"Expected precision set to 0, but found {p}")
    else:
        assert float(current_p[2]) == p, (f"Expected precision {p}, but found {current_p[2]} in {current_p}")

    current_s = next((ss for ss in synth_soundness if ss[1] == name), None)

    assert current_s is not None, f"No record found with name '{name}'"
    if current_s[2] == "nan":
        assert s == 0, (f"Expected soundness set to 0, but found {s}")
    else:
        assert float(current_s[2]) == s, (f"Expected soundness {s}, but found {current_s[2]} in {current_s}")

def print_stats(precisions, soundnesses, num_synth_timeout, num_synth_unsat, num_synth_unknown, num_progs):
    precision1_and_soundness1 = 0
    precisionless1_and_soundness1 = 0
    precision05_and_soundnessN = 0
    precisionless1_and_soundnessless1 = 0
    precision1_and_soundnessless1 = 0

    precision_list = []
    soundness_list = []

    assert len(precisions) == len(soundnesses)

    for (precision,soundness) in zip(precisions, soundnesses):
        assert len(precision) == len(soundness)
        if len(precision) > 0:

            try:
                p = float(precision[-1])
                s = float(soundness[-1])

                precision_list.append(p)
                soundness_list.append(s)

                if p == 1 and s == 1:
                    precision1_and_soundness1 += 1
                elif p < 1 and s == 1:
                    precisionless1_and_soundness1 += 1
                elif p == 0.5 and soundness[-1] == "nan":
                    precision05_and_soundnessN += 1
                elif p == 1 and s < 1:
                    precision1_and_soundnessless1 += 1
                elif p < 1 and s < 1:
                    precisionless1_and_soundnessless1 += 1
            except ValueError:
                pass

    unknown = num_progs - (precision1_and_soundness1 +
                           precisionless1_and_soundness1 +
                           precision05_and_soundnessN +
                           precisionless1_and_soundnessless1 +
                           precision1_and_soundnessless1)
    unknown = unknown - num_synth_timeout - num_synth_unsat
    if args.prog_id_start is not None and args.prog_id_end is not None:
        assert unknown == num_synth_unknown, f"Expected {num_synth_unknown} unknown, got {unknown}"

    print("Precision 1 & Soundness 1\t:", precision1_and_soundness1)
    print("Precision < 1 & Soundness 1\t:", precisionless1_and_soundness1)
    print("Precision 0.5 & Soundness N(1)\t:", precision05_and_soundnessN)
    print(f"  avg. (Precision 1 and < 1)\t=", statistics.mean(precision_list) if precision_list else 0)
    precisionless1_list = [p for p in precision_list if p < 1]
    print(f"  avg. (Precision < 1)\t\t=", statistics.mean(precisionless1_list) if precisionless1_list else 0)
    print(f"  avg. Soundness\t\t=", statistics.mean(soundness_list) if soundness_list else 0)
    print("Precision < 1 & Soundness < 1\t:", precisionless1_and_soundnessless1)
    print("Precision 1 & Soundness < 1\t:", precision1_and_soundnessless1)
    print("Timeout\t:", num_synth_timeout)
    print("Unsat\t:", num_synth_unsat)
    print("Unknown\t:", unknown)



def get_exp_time(exp, listname_noprefix):
    exp_metadata = filter(lambda x: x.kind.startswith("time") and (x.name.split('.')[1] == listname_noprefix), exp.get_metadata())
    exp_time = list(map(lambda x: (x.kind, x.name, x.value), exp_metadata))
    return exp_time

def get_synth_eval_exps_time(synth_eval_data, listname_noprefix):
    synth_eval_exps_ids_name = synth_eval_data[0][1].split('.')[1]
    assert listname_noprefix == synth_eval_exps_ids_name
    synth_eval_exps_ids_line = synth_eval_data[0][2].splitlines()[0]
    synth_eval_exps_ids = list(map(int, re.findall(r'\(Exp,\s*id=(\d+)\)', synth_eval_exps_ids_line)))

    if args.check:
        for data in synth_eval_data[1:]:
            line = data[2].splitlines()[0]
            ids = list(map(int, re.findall(r'\(Exp,\s*id=(\d+)\)', line)))
            assert ids == synth_eval_exps_ids

    synth_eval_exps_time = 0
    for exp_id in synth_eval_exps_ids:
        exp = experiment.Experiment(db, exp_id)
        exp_eval_time = get_exp_time(exp, listname_noprefix)
        assert len(exp_eval_time) == 1
        exp_eval_time_value = exp_eval_time[0][2]
        synth_eval_exps_time += float(exp_eval_time_value)

    return synth_eval_exps_time

def get_synth_result(prog):
    synth_res_metadata = filter(lambda x: x.kind.startswith("synth_result"), prog.get_metadata())
    synth_res = list(map(lambda x: (int(remove_prefix(x.kind, "synth_result")), x.name, x.value), synth_res_metadata))
    synth_res_ordered = sorted(synth_res, key=lambda x: x[0])
    return synth_res_ordered
def get_synth_time(prog):
    synth_time_metadata = filter(lambda x: x.kind.startswith("synth_time"), prog.get_metadata())
    synth_time = list(map(lambda x: (x.kind, x.name, f"{float(x.value):.2f}"), synth_time_metadata))
    return synth_time
def get_synth_prog_time(prog):
    synth_prog_time_metadata = filter(lambda x: x.kind == "synth_tot_time", prog.get_metadata())
    synth_prog_time = list(map(lambda x: (x.kind, x.name, f"{float(x.value):.2f}"), synth_prog_time_metadata))
    return synth_prog_time
def get_synth_eval_data(prog):
    synth_eval_data_metadata = filter(lambda x: x.kind.startswith("synth_eval_data"), prog.get_metadata())
    synth_eval_data = list(map(lambda x: (x.kind, x.name, x.value), synth_eval_data_metadata))
    return synth_eval_data
def get_synth_eval_time(prog):
    synth_eval_time_metadata = filter(lambda x: x.kind.startswith("synth_eval_time"), prog.get_metadata())
    synth_eval_time = list(map(lambda x: (x.kind, x.name, f"{float(x.value):.2f}"), synth_eval_time_metadata))
    return synth_eval_time
def get_synth_debug_info(prog):
    synth_debug_info_metadata = filter(lambda x: x.kind.startswith("synth_debug_info"), prog.get_metadata())
    synth_debug_info = list(map(lambda x: (x.kind, x.name, x.value), synth_debug_info_metadata))
    return synth_debug_info
def get_synth_precision(prog):
    synth_precision_metadata = filter(lambda x: x.kind.startswith("precision"), prog.get_metadata())
    synth_precisions = list(map(lambda x: (x.kind, x.name, f"{float(x.value):.2f}"), synth_precision_metadata))
    return synth_precisions
def get_synth_soundness(prog):
    synth_soundness_metadata = filter(lambda x: x.kind.startswith("soundness"), prog.get_metadata())
    synth_soundness = list(map(lambda x: (x.kind, x.name, f"{float(x.value):.2f}"), synth_soundness_metadata))
    return synth_soundness
def get_synth_rkt_output(prog):
    synth_rkt_output_metadata = filter(lambda x: x.kind.startswith("synth_rkt_output"), prog.get_metadata())
    synth_rkt_output = list(map(lambda x: (x.kind, x.name, x.value), synth_rkt_output_metadata))
    return synth_rkt_output
def get_prog_log(prog):
    log_metadata = filter(lambda x: x.kind == "log", prog.get_metadata())
    log = list(map(lambda x: x.value, log_metadata))
    assert len(log) == 1
    return log[0]

def order_synth_res_by_name(l):
    return sorted(l, key=itemgetter(1))
def group_synth_res_by_name(l):
    data_ordered = order_synth_res_by_name(l)
    data_grouped = { key: list(group) for key, group in groupby(data_ordered, key=itemgetter(1)) }
    return data_grouped


listname_noprefix = remove_prefix(listname, "HOLBA.")

synth_iterations = []
synth_precisions = []
synth_soundnesses = []
synth_specificities = []
synth_recalls = []
synth_times = []
synth_eval_times = []
synth_eval_exps_times = []
synth_prog_times = []
synth_prog_no_eval_times = []
synth_timeouts = []
synth_unsats = []
synth_errors = []
synth_unknown = []
marker_end_lines = { "no experiments generated", "no counterexamples found" }


for prog in progs:
    print("=" * 100)

    prog_id = prog[1].get_prog_id()

    if (args.prog_id_start is not None and prog_id < args.prog_id_start):
        continue

    if (args.prog_id_end is not None and prog_id > args.prog_id_end):
        continue

    code_asm              = prog[1].get_code()
    synth_res             = get_synth_result(prog[1]) if not args.hide_result else []
    synth_rkt_output      = get_synth_rkt_output(prog[1]) if args.rkt_output else []
    synth_precision       = get_synth_precision(prog[1])
    synth_soundness       = get_synth_soundness(prog[1])
    synth_time            = get_synth_time(prog[1]) if args.time else []
    synth_debug_info      = get_synth_debug_info(prog[1]) if args.debug else []
    synth_eval_data       = get_synth_eval_data(prog[1]) if args.eval_data else []
    synth_eval_time       = get_synth_eval_time(prog[1]) if args.eval_time else []
    prog_log              = get_prog_log(prog[1])

    last_line = prog_log.strip().split("\n")[-1]

    synth_metrics = []
    synth_specificity = []
    synth_recall = []

    if args.metrics:
        synth_eval_data_ = synth_eval_data if args.eval_data else get_synth_eval_data(prog[1])
        for (kind,name,value) in synth_eval_data_:
            metrics_line = value.strip().split("\n")[-1]
            metrics = parse_metrics(metrics_line)

            check_metrics(name, synth_precision, synth_soundness, metrics)

            synth_metrics.append(("synth_metrics",name,metrics))

            recall = safe_divide(metrics["TP"], (metrics["TP"]+metrics["FN"]))
            synth_recall.append(("recall",name,str(recall)))

            specificity = round(metrics["TN"]/(metrics["TN"]+metrics["FP"]), 2)
            synth_specificity.append(("specificity",name,str(specificity)))


    data = (synth_res +
            synth_debug_info +
            synth_time +
            synth_precision +
            synth_soundness +
            synth_specificity +
            synth_recall +
            synth_eval_data +
            synth_eval_time +
            synth_metrics +
            synth_rkt_output
            )
    synth_data = order_synth_res_by_name(data)

    print(f"prog_id = {prog_id}")
    print("="*20)
    print("="*20)
    print(code_asm)
    print("="*20)

    iteration = 0
    current_srn = None

    for (srk,srn,srv) in synth_data:
        if current_srn != srn:
            current_srn = srn
            iteration += 1

            print("_"*80)
            print(f"Iteration {iteration}: {srn}")

        print(f"{srk}:")
        print(srv)
        print()

    print("="*20)

    synth_res_grouped = group_synth_res_by_name(synth_res)
    last_synth_res = next(reversed(synth_res_grouped.values()), [])

    if last_synth_res and all(srv == "Timeout" for (srk,srn,srv) in last_synth_res):
        synth_timeouts.append(prog_id)
    elif last_synth_res and all(srv == "Unsat" for (srk,srn,srv) in last_synth_res):
        synth_unsats.append(prog_id)
    elif last_synth_res and all(srv.startswith("Error") for (srk,srn,srv) in last_synth_res):
        synth_errors.append(prog_id)
    elif last_line in marker_end_lines:
        synth_precisions.append([p for (_,_,p) in synth_precision])
        synth_soundnesses.append([s for (_,_,s) in synth_soundness])
        synth_times.append([s for (_,_,s) in synth_time])
        synth_specificities.append([sp for (_,_,sp) in synth_specificity])
        synth_recalls.append([r for (_,_,r) in synth_recall])
        synth_iterations.append(iteration)
    else:
        synth_unknown.append(prog_id)


    synth_eval_exps_time_tot = None
    synth_eval_time_tot = None

    if args.eval_time:
        synth_eval_data_ = synth_eval_data if args.eval_data else get_synth_eval_data(prog[1])
        synth_eval_exps_time_tot = get_synth_eval_exps_time(synth_eval_data_, listname_noprefix)
        synth_eval_exps_times.append(synth_eval_exps_time_tot)
        synth_eval_time_tot = sum(float(s) for (_,_,s) in synth_eval_time)
        synth_eval_times.append(synth_eval_time_tot)

    if args.prog_time:
        synth_prog_time = get_synth_prog_time(prog[1])

        if len(synth_prog_time) == 1:
            synth_prog_time_value = float(synth_prog_time[0][2])
            synth_prog_times.append(synth_prog_time_value)

            if args.eval_time and synth_eval_exps_time_tot is not None and synth_eval_time_tot is not None:
                synth_prog_eval_time = synth_eval_exps_time_tot + synth_eval_time_tot
                synth_prog_no_eval_time = synth_prog_time_value - synth_prog_eval_time
                synth_prog_no_eval_times.append(synth_prog_no_eval_time)
        else:
            assert len(synth_prog_time) == 0, f"Expected synth_prog_time to be empty, but found {len(synth_prog_time)}"



if args.print_debug:
    print("----DEBUG----")
    print("Precisions list:", synth_precisions)
    print("Soundnesses list:", synth_soundnesses)
    #print("Specificities list:", synth_specificities)
    print("Time list:", synth_times)
    #print("Eval Time list:", synth_eval_times)
    print("Iterations list:", synth_iterations)
    print("Program Time list:", synth_prog_times)
    print("="*80)


if args.statistics:
    print("----Statistics----")

    if args.print_extra:
        print("Programs with synthesis timeout\t:", synth_timeouts)
        print("Programs with synthesis unsat\t:", synth_unsats)
        print("Programs with synthesis error\t:", synth_errors)
        print("Programs with unknown outcome\t:", synth_unknown)
        print("="*80)

    if args.full_statistics:
        tot_synth_prog_time = sum(synth_prog_times)
        avg_synth_prog_time = statistics.mean(float(t) for t in synth_prog_times) if synth_prog_times else 0
        print(f"tot. synth prog time\t\t= {float(tot_synth_prog_time):.2f}s ====>", datetime.timedelta(seconds=round(tot_synth_prog_time)))
        print(f"avg. synth prog time\t\t= {float(avg_synth_prog_time):.2f}s ====>", datetime.timedelta(seconds=round(avg_synth_prog_time)))

        if args.eval_time:
            tot_synth_prog_no_eval_time = sum(synth_prog_no_eval_times)
            avg_synth_prog_no_eval_time = statistics.mean(synth_prog_no_eval_times) if synth_prog_no_eval_times else 0
            print(f"tot. synth prog time (no eval)\t= {float(tot_synth_prog_no_eval_time):.2f}s ====>", datetime.timedelta(seconds=round(tot_synth_prog_no_eval_time)))
            print(f"avg. synth prog time (no eval)\t= {float(avg_synth_prog_no_eval_time):.2f}s ====>", datetime.timedelta(seconds=round(avg_synth_prog_no_eval_time)))

        print("="*80)

        print(f"avg. synth. iterations\t\t=", statistics.mean(synth_iterations) if synth_iterations else 0)

        all_synth_times = [float(x) for sublist in synth_times for x in sublist]
        tot_synth_time = sum(all_synth_times)
        avg_synth_time = statistics.mean(all_synth_times) if all_synth_times else 0
        print(f"tot. synth time\t\t\t= {float(tot_synth_time):.2f}s ====>", datetime.timedelta(seconds=round(tot_synth_time)))
        print(f"avg. synth time (overall)\t= {float(avg_synth_time):.2f}s ====>", datetime.timedelta(seconds=round(avg_synth_time)))
        print("="*80)

        if args.eval_time:
            tot_synth_eval_exps_times = sum(synth_eval_exps_times)
            avg_synth_eval_exps_times = statistics.mean(synth_eval_exps_times) if synth_eval_exps_times else 0
            tot_synth_eval_time = sum(synth_eval_times)
            avg_synth_eval_time = statistics.mean(synth_eval_times) if synth_eval_times else 0

            print(f"tot. synth eval exps time\t\t= {float(tot_synth_eval_exps_times):.2f}s ====>", datetime.timedelta(seconds=round(tot_synth_eval_exps_times)))
            print(f"avg. synth eval exps time (per prog)\t= {float(avg_synth_eval_exps_times):.2f}s ====>", datetime.timedelta(seconds=round(avg_synth_eval_exps_times)))
            print(f"tot. synth eval time\t\t\t= {float(tot_synth_eval_time):.2f}s ====>", datetime.timedelta(seconds=round(tot_synth_eval_time)))
            print(f"avg. synth eval time (per prog)\t\t= {float(avg_synth_eval_time):.2f}s ====>", datetime.timedelta(seconds=round(avg_synth_eval_time)))
            print("="*80)

    if args.metrics:
        if args.check:
            assert total_length(synth_precisions) == total_length(synth_soundnesses) == sum(synth_iterations)
        assert len(synth_specificities) == len(synth_precisions)
        assert total_length(synth_specificities) == total_length(synth_precisions)
        #print(f"avg. Specificities\t=", mean_of_nested_list_str(synth_specificities))
        print(f"avg. Specificities\t=", safe_mean(float(sps[-1]) for sps in get_non_empty_sublists(synth_specificities)))

        assert len(synth_recalls) == len(synth_precisions)
        assert total_length(synth_recalls) == total_length(synth_precisions)
        print(f"avg. Recalls\t=", safe_mean(float(rs[-1]) for rs in get_non_empty_sublists(synth_recalls)))

        assert len(synth_soundnesses) == len(synth_precisions)
        assert total_length(synth_soundnesses) == total_length(synth_precisions)
        print(f"avg. Soundness\t=", safe_mean(float(s[-1]) for s in get_non_empty_sublists(synth_soundnesses)))
        print("="*80)

    if args.metrics:
        print_stats(synth_precisions, synth_recalls, len(synth_timeouts), len(synth_unsats), len(synth_unknown), len(progs))
    else:
        assert all(not rs for rs in synth_recalls)
        print_stats(synth_precisions, synth_soundnesses, len(synth_timeouts), len(synth_unsats), len(synth_unknown), len(progs))



