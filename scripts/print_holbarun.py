#!/usr/bin/env python3

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), "../lib"))

import argparse
import logging

import logsdb as ldb
import logslist
import holbarun

import datetime

# parse arguments
parser = argparse.ArgumentParser()
parser.add_argument("-db",  "--db_file",  help="path to the database file")
parser.add_argument("-rn",  "--run_name", help="name of holba run")
parser.add_argument("-rid", "--run_id",   help="holba run id")
parser.add_argument("-t",   "--time",     help="print the execution time of the selected run", action="store_true")
parser.add_argument("-c",   "--contract", help="print contract info", action="store_true")
parser.add_argument("-v",   "--verbose",  help="increase output verbosity", action="store_true")
args = parser.parse_args()

# set log level
if args.verbose:
	logging.basicConfig(stream=sys.stderr, level=logging.DEBUG)
else:
	logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

run_name = args.run_name
run_id = args.run_id
run = None

if run_name != None and run_id != None:
	raise Exception("only one, either run_name or run_id should be set")

print("opening db...")
print()
db = ldb.LogsDB(db_file=args.db_file, read_only=True)
db.connect()

# collect run
if run_name != None:
	runs = holbarun.HolbaRun._get_all(db)
	runs = [run for run in runs if run.get_name() == run_name]
	assert len(runs) == 1, f"Expected one run '{run_name}', found {len(runs)}"
	run = runs[0]
elif run_id != None:
	run = holbarun.HolbaRun(db, int(run_id))
else:
	runs = holbarun.HolbaRun._get_all(db)
	print("Holba Runs:")
	for run_ in runs:
		print(run_.get_name())


if run != None:
	print(run)
	print()

	def get_holbarun_metadata(run, key):
		holbarun_metadata = filter(lambda x: x.kind == key, run.get_metadata())
		holbarun_metadata = list(map(lambda x: x.value, holbarun_metadata))
		assert len(holbarun_metadata) == 1, f"Expected one entry for '{key}', got {len(holbarun_metadata)}"
		return holbarun_metadata[0]


	if args.time:
		holbarun_meta_logs = filter(lambda x: x.kind == "log", run.get_metadata())
		holbarun_logs = list(map(lambda x: x.value, holbarun_meta_logs))

		print("-"*70)
		time_s_tot = 0.0
		time1_s = None

		for log in holbarun_logs:
			last_line = log.strip().split("\n")[-1]
			print(last_line)

			if "Duration:" in last_line:
				try:
					time_s = float(last_line.split("Duration:")[-1].strip().rstrip("s"))

					if time1_s is None:
					    time1_s = time_s

					time_s_tot += time_s

				except ValueError:
					print("Error parsing time")
			else:
				print("No time info found")

		time_td = datetime.timedelta(seconds=round(time_s_tot))
		print(f"Total time: {time_s_tot:.2f}s ====> {time_td}")


	if args.contract:
		num_contract_exps_tot = get_holbarun_metadata(run, "num_contract_obs_model_exps")
		num_contract_exps_sorted = get_holbarun_metadata(run, "num_contract_obs_model_sorted")
		num_contract_exps_min = get_holbarun_metadata(run, "num_contract_obs_model_min")
		num_contract_exps_final = get_holbarun_metadata(run, "num_contract_obs_model_final")
		contract_final = get_holbarun_metadata(run, "contract_obs_model_final")
		contract_min_time_s = float(get_holbarun_metadata(run, "contract_obs_model_min_time"))
		contract_min_time_td = datetime.timedelta(seconds=round(contract_min_time_s))

		print("-"*70)
		print(f"Number contract clauses total: {num_contract_exps_tot}")
		print(f"Number contract clauses sorted: {num_contract_exps_sorted}")
		print(f"Number contract clauses (after first minimization): {num_contract_exps_min}")
		print(f"Number contract clauses (after complete minimization): {num_contract_exps_final}")
		print(f"Contract minimization time: {contract_min_time_s:.2f}s ====> {contract_min_time_td}")

		if args.time and time1_s is not None:
				time1_plus_contract_min_time_s = time1_s + contract_min_time_s
				time1_plus_contract_min_time_td = datetime.timedelta(seconds=round(time1_plus_contract_min_time_s))
				print(f"Time1 + Contract minimization time: {time1_plus_contract_min_time_s:.2f}s ====> {time1_plus_contract_min_time_td}")

		print("-"*70)
		print(f"Final Contract:\n{contract_final}")
		print("-"*70)

