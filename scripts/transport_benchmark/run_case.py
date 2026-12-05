#!/usr/bin/env python3
"""Capture one case from a disposable Java 21 server with the transport probe."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import time


def run(server, output, name, mode, x, z, ticks):
    if not re.fullmatch(r'[a-z0-9_-]+', name):
        raise ValueError('invalid case name')
    if not (100 <= ticks <= 2400 and -20_000 <= x <= 20_000 and -20_000 <= z <= 20_000):
        raise ValueError('case is outside the probe coordinate or tick limits')
    properties = dict(line.split('=', 1) for line in (server / 'server.properties').read_text().splitlines()
                      if line and not line.startswith('#') and '=' in line)
    if any(properties.get(key) != value for key, value in {
        'server-ip': '127.0.0.1', 'level-name': 'transport-baseline', 'online-mode': 'true',
    }.items()):
        raise ValueError('use a disposable loopback transport-baseline server with online-mode=true')
    fifo = server / 'control'
    if not stat.S_ISFIFO(fifo.lstat().st_mode):
        raise ValueError('server control must be a FIFO')
    log = server / 'probe-server.log'
    result = server / f'transport-{name}.json'
    if result.exists():
        raise ValueError('choose an unused case name')
    output.mkdir(parents=True, exist_ok=False)
    offset = log.stat().st_size

    def send(command):
        descriptor = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(command + '\n')

    def wait_for(needle, limit):
        deadline = time.monotonic() + limit
        while time.monotonic() < deadline:
            with log.open(errors='replace') as stream:
                stream.seek(offset)
                text = stream.read()
            if needle in text:
                return text
            if 'Stopping server' in text or 'Encountered an unexpected exception' in text:
                raise RuntimeError(f'server stopped before {needle}')
            time.sleep(0.5)
        raise TimeoutError(needle)

    spark_before = set(server.rglob('*.sparkprofile'))
    jfr_before = set((server / 'debug').glob('*.jfr'))
    send('spark profiler start --thread *')
    wait_for('Profiler is now running!', 30)
    jfr_started = False
    try:
        send('jfr start')
        wait_for('JFR profiling started', 30)
        jfr_started = True
        send(f'transportprobe {name} {mode} {x} {z} {ticks}')
        wait_for(f'TRANSPORT done {name}', 180)
        send('spark tps')
        wait_for('TPS from last 5s', 20)
    finally:
        send('spark profiler stop --save-to-file')
        if jfr_started:
            send('jfr stop')
        wait_for('Profiler stopped & save complete!', 60)
        text = wait_for('stopped and dumped', 60) if jfr_started else wait_for('Profiler stopped & save complete!', 1)
        (output / 'console.log').write_text(text)
    shutil.copyfile(result, output / 'metrics.json')
    for suffix, before, paths in [('sparkprofile', spark_before, server.rglob('*.sparkprofile')),
                                  ('jfr', jfr_before, (server / 'debug').glob('*.jfr'))]:
        generated = set(paths) - before
        if len(generated) != 1:
            raise RuntimeError(f'expected one local {suffix} capture, got {len(generated)}')
        shutil.copyfile(generated.pop(), output / f'capture.{suffix}')
    print(json.dumps(json.loads(result.read_text()), ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('server', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('name')
    parser.add_argument('mode', choices=['idle', 'walk', 'stream', 'air', 'ground', 'npc'])
    parser.add_argument('x', type=int)
    parser.add_argument('z', type=int)
    parser.add_argument('ticks', type=int)
    args = parser.parse_args()
    run(args.server, args.output, args.name, args.mode, args.x, args.z, args.ticks)


if __name__ == '__main__':
    main()
