# flake8: noqa
"""meter.py <command ...>: start a program which writes "@name seconds" when something is to be measured, and measure it from outside, with all its processes. One hundred per cent is the whole computer. A line "!pid" names a process which does not count."""
import sys, time, subprocess, threading, collections, psutil
GPU = "while ($true) { $t = [DateTimeOffset]::Now.ToUnixTimeMilliseconds(); foreach ($s in (Get-Counter '\\GPU Engine(*)\\Utilization Percentage' -ErrorAction SilentlyContinue).CounterSamples) { if ($s.CookedValue -gt 0.05 -and $s.InstanceName -match 'pid_(\\d+).*engtype_(.*)') { \"$t $($Matches[1]) $($Matches[2].Replace(' ','')) $([math]::Round($s.CookedValue,1).ToString([cultureinfo]::InvariantCulture))\" } }; [Console]::Out.Flush() }"
class Meter:
    def __init__(self, pid):
        self.root = psutil.Process(pid); self.others = set(); self.lines = []
        self.gpu = subprocess.Popen(['powershell', '-NoProfile', '-Command', GPU], stdout=subprocess.PIPE, text=True); threading.Thread(target=lambda: [self.lines.append(l.split()) for l in self.gpu.stdout], daemon=True).start()
    def family(self):
        found, res = [self.root], []
        while found:
            p = found.pop()
            if p.pid in self.others: continue
            res.append(p)
            try: found += p.children()
            except psutil.Error: pass
        return res
    def times(self):
        res = {}
        for p in self.family():
            try: t = p.cpu_times(); res[p.pid] = (t.user + t.system, 'web' if 'QtWebEngine' in p.name() else 'program' if p.name().lower() in ('python.exe', 'openlp.exe') else p.name())
            except psutil.Error: pass
        return res
    def measure(self, name, seconds):
        a, t, stamp = self.times(), time.perf_counter(), time.time() * 1000; time.sleep(seconds); b, dt = self.times(), time.perf_counter() - t; end = time.time() * 1000
        k = 100 / dt / psutil.cpu_count(); parts = collections.Counter()
        for pid, (used, kind) in b.items(): parts[kind] += (used - a.get(pid, (used if pid in a else 0,))[0]) * k
        ram, sizes = 0, []
        for p in self.family():
            try: size = p.memory_full_info().uss / 2 ** 20; ram += size; sizes.append(round(size))
            except psutil.Error: pass
        time.sleep(.3); times = {l[0] for l in self.lines if len(l) == 4 and stamp < int(l[0]) < end}; engines = collections.Counter()
        for l in list(self.lines):
            if len(l) == 4 and l[0] in times and int(l[1]) in b: engines[l[2]] += float(l[3]) / len(times)
        print(f'{name:32} cpu {sum(parts.values()):5.1f}% ({", ".join(f"{x} {v:.1f}" for x, v in parts.most_common() if v >= .05)})  ram {ram:5.0f} MB {sizes}  gpu {", ".join(f"{x} {v:.0f}%" for x, v in engines.most_common() if v >= .5) or "-"}', flush=True)
if __name__ == '__main__':
    child = subprocess.Popen(sys.argv[1:], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace'); meter = Meter(child.pid)
    for line in child.stdout:
        if line.startswith('@'): name, seconds = line[1:].rsplit(' ', 1); threading.Thread(target=meter.measure, args=(name, float(seconds))).start()
        elif line.startswith('!'): meter.others.add(int(line[1:]))
        else: print(line, end='', flush=True)
    meter.gpu.kill()
