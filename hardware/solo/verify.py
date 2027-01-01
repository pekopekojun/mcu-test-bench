"""Check exported placement tables for the R0 board pair."""
import csv
from collections import Counter
from pathlib import Path

def read(board):
    with (Path(__file__).parent / board / (board + '.csv')).open() as f:
        rows = list(csv.DictReader(f))
    counts = Counter(row['Net'] for row in rows)
    assert all(n >= 2 for n in counts.values())
    return {(r['Ref'], int(r['Pin'])): r for r in rows}

base, panel = read('base'), read('panel')
for ref, grounds in [('J1', 16), ('J6', 14)]:
    signals = []
    for i in range(1, 41):
        a, b = base[ref, i], panel[ref, i]
        assert a['Side'] == 'F' and b['Side'] == 'B'
        assert a['Net'] == b['Net'] != 'NC'
        for k, offset in [('X_mm', 0.0), ('Y_mm', 54.102)]:
            assert abs(float(a[k])-float(b[k])-offset) < 0.001
        signals.append(a['Net'])
    assert signals.count('GND') == grounds and len(set(signals)) == 41-grounds
for i, pin in enumerate([31,32,34],1):
    assert base['J2',pin]['Net'] == panel['JM',i+1]['Net'] == 'M'+str(i)
print('80 contacts and 3 ADC channels OK')
expected = """U1 U2 GND GP2 GP3 I1 I2 GND NC NC U3 GP9 GND T1 T2 Q1 Q2 GND Q3 Q4
S4 S1 GND S2 S3 X1 X2 GND X3 NC M1 M2 GND M3 NC NC NC GND NC NC""".split()
for i, signal in enumerate(expected, 1):
    assert base['J2', i]['Net'] == signal
assert set(r for r, _ in base) == set('J1 J2 J4A J4B J5 J6 SG1 JPL JPM1 JPM2 JPM3'.split())
for i, name in enumerate(['T3', 'P1', 'P2'], 1):
    assert [base['JPM'+str(i), j]['Net'] for j in range(1,5)] == [
        name, expected[[11,3,4][i-1]], 'DIO'+str(i), 'D'+str(i)]
print('Single Pico and JP-M OK')
