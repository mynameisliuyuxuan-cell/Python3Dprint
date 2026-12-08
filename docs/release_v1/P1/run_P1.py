from pathlib import Path
import subprocess,sys,json,hashlib,os
ROOT=Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint')
OUT=ROOT/'docs'/'release_v1'/'P1'
OUT.mkdir(parents=True,exist_ok=True)
def digest():
    paths=[]
    for directory in ('1208','1117','1110','1027'):
        paths.extend((ROOT/directory).glob('*.py'))
        paths.extend((ROOT/directory).glob('*.qss'))
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
before=digest();results=[]
for filename in ('test_mesh_1208.py','test_practical_1208.py'):
    run=subprocess.run([sys.executable,str(ROOT/'1208'/filename)],cwd=ROOT,
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/(filename+'.log')).write_bytes(run.stdout)
    results.append(dict(test=filename,exit_code=run.returncode))
    print(filename,run.returncode,flush=True)
    if run.returncode:raise RuntimeError('Baseline test failed')
script=(ROOT/'docs'/'final_ui'/'capture_baseline.py').read_text(encoding='utf-8-sig')
script=script.replace("Path('final_ui_audit')","Path('before')")
(OUT/'capture_P1.py').write_text(script,encoding='utf-8')
run=subprocess.run([sys.executable,str(OUT/'capture_P1.py')],cwd=OUT,
    stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'capture.log').write_bytes(run.stdout)
if run.returncode:raise RuntimeError('Screenshot baseline failed')
assert len(list((OUT/'before').glob('*.png')))==7
after=digest();assert before==after,'Product source changed during baseline run'
(OUT/'source_sha256.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
(OUT/'results.json').write_text(json.dumps(dict(tests=results,screenshots=7,product_source_unchanged=True),indent=2),encoding='utf-8')
print('P1: 17 tests passed; 7 screenshots; source hashes unchanged',flush=True)
