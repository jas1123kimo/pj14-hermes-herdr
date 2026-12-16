"""Two independent readers, one host-side acceptance check."""
import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
ROLES = {"ticks": "Calculate whole timer ticks, rounding up.",
         "us": "Extract the exact times in microseconds BEFORE rounding."}


def cli(*args, timeout=15, cwd=ROOT):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                          check=True, timeout=timeout).stdout


def worker(folder, role, mode):
    prompt = (ROLES[role] + ' Return ONLY plain JSON {"program":integer,"erase":integer}. '
              'Use no tools.\n' + (folder / 'spec.txt').read_text())
    result = {"role": role, "prompt": prompt}
    try:
        if mode == 'live':
            with tempfile.TemporaryDirectory() as work:
                raw = cli("hermes", "-z", prompt, timeout=120, cwd=work)
        elif role == 'us':
            raw = '{"program":1250,"erase":4010}'
        else:
            raw = '{"program":62,"erase":200}' if mode == 'conflict' else '{"program":63,"erase":201}'
        result['raw'] = raw
        data = json.loads(raw)
        if (type(data) is not dict or set(data) != {'program', 'erase'} or
                any(type(n) is not int or not 1 <= n <= 65535 for n in data.values())):
            raise ValueError("Expected two integers in 1..65535")
        result["values"] = data
    except Exception as error:
        result["error"] = str(error)
    tmp = folder / (role + '.tmp')
    tmp.write_text(json.dumps(result, indent=2))
    tmp.replace(folder / (role + '.json'))
    print(role, result.get('values', result.get('error')), flush=True)


def dispatch(folder, mode, panes):
    if not panes:
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda role: worker(folder, role, mode), ROLES))
        return
    for role, direction in zip(ROLES, ['right', 'down']):
        answer = cli('herdr', 'pane', 'split', '--current', '--direction', direction,
                     '--cwd', str(ROOT))
        pane = json.loads(answer)['result']['pane']['pane_id']
        command = shlex.join([sys.executable, str(ROOT/'main.py'), '--worker', role,
                              '--folder', str(folder), '--mode', mode])
        cli('herdr', 'pane', 'run', str(pane), command)
    deadline = time.monotonic() + 150
    while not all((folder / f'{r}.json').exists() for r in ROLES):
        if time.monotonic() >= deadline:
            raise TimeoutError('Missing worker output')
        time.sleep(.2)


def check(folder, report):
    outputs = {r: json.loads((folder / f'{r}.json').read_text()) for r in ROLES}
    report["workers"] = outputs
    for role, result in outputs.items():
        if 'error' in result or result['role'] != role:
            raise ValueError(result.get('error', 'role mismatch'))
    ticks = outputs['ticks']['values']
    expected = {k: (v + 19)//20 for k, v in outputs['us']['values'].items()}
    report['expected_ticks'] = expected
    if ticks != expected:
        raise ValueError(f"DISAGREE: {ticks} vs {expected}")
    header = ''.join(f'constexpr unsigned short {key.upper()} = {ticks[key]};\n'
                     for key in ('program', 'erase'))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/'candidate.h').write_text(header)
        shutil.copyfile(ROOT/'timer.cpp', path/'timer.cpp')
        cli('g++', '-std=c++17', 'timer.cpp', '-o', 'timer', cwd=path, timeout=30)
        report['test'] = cli('./timer', cwd=path)
    (folder/'candidate.h').write_text(header)


def run(mode, panes=False, base=ROOT/'runs'):
    base.mkdir(exist_ok=True, parents=True)
    folder = Path(tempfile.mkdtemp(dir=base.resolve(), prefix=mode+'-'))
    report = dict(mode=mode, herdr=panes, status='HOLD')
    try:
        shutil.copyfile(ROOT/'spec.txt', folder/'spec.txt')
        dispatch(folder, mode, panes)
        check(folder, report)
        report['status'] = 'READY_FOR_REVIEW'
    except Exception as error:
        report['error'] = str(error)
        if isinstance(error, subprocess.CalledProcessError):
            report['diagnostic'] = (error.stdout + error.stderr)[:1200]
    (folder/'report.json').write_text(json.dumps(report, indent=2))
    print(report.get('test', report.get('error')), report['status'], folder)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['demo','conflict','live'], default='demo')
    parser.add_argument('--herdr', action='store_true')
    parser.add_argument('--worker', choices=ROLES, help=argparse.SUPPRESS)
    parser.add_argument('--folder', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args.folder, args.worker, args.mode)
    else:
        sys.exit(int(run(args.mode, args.herdr)['status'] == 'HOLD'))
