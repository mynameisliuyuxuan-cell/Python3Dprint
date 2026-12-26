from pathlib import Path
import hashlib,json,subprocess,zipfile
ROOT=Path(__file__).resolve().parents[1];release=ROOT/'release';release.mkdir(exist_ok=True)
bundle=ROOT/'../dist/LayerLab';out=ROOT/'../verification'
records=json.loads((out/'isolated_launch.json').read_text(encoding='utf-8'))
if [x['mode'] for x in records]!=['full','no_prusa'] or not all(
    x['passed'] and x['exit_code']==0 and x['independent_imports'] and not x['remaining_children']
    and x['process_probe_exit']==0 and x['bundle_hash']==hashlib.sha256((bundle/'LayerLab.exe').read_bytes()).hexdigest()
    for x in records):
    raise SystemExit('Run validate_candidate.py for both modes first')
def archive(path,files):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
        for source,name in files:z.write(source,name)
    with zipfile.ZipFile(path) as z:assert z.testzip() is None
    return dict(file=path.name,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
files=sorted(p for p in bundle.rglob('*') if p.is_file())
software=archive(release/'LayerLab-v1.0-course-Porous-Windows-x64.zip',[(p,'LayerLab/'+p.relative_to(bundle).as_posix()) for p in files])
# Complete Python history plus build inputs; omit ignored/private data and historical large models.
tracked=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode('utf-8').split('\0')
selected=[]
for name in tracked:
    if not name or name.startswith(('.idea/','sources/')):continue
    if name.startswith('docs/release_v1/P5/') and name.endswith(('artifact_manifest.json','package_files_sha256.json')):continue
    p=ROOT/name
    if not p.is_file():continue
    text=p.suffix.lower() in ('.py','.ps1','.spec','.qss','.toml','.md','.txt','.json') or p.name in ('LICENSE','.gitignore')
    runtime=name.startswith('1124/models/') or name=='1027/ORIGAMI_Chat_Free.obj' or name.startswith(('1208/assets/','1208/icons/','1208/samples/','1117/ui_icons/','assets/brand/'))
    screenshots=name.startswith(('docs/release_v1/P5/','docs/release_v1/Porous/')) and p.suffix.lower()=='.png'
    if text or runtime or screenshots:selected.append((p,'LayerLab-Source/'+name))
source=archive(release/'LayerLab-v1.0-course-Porous-Source.zip',selected)
manifest=dict(software=software,source=source,exe_sha256=hashlib.sha256((bundle/'LayerLab.exe').read_bytes()).hexdigest(),bundle_bytes=sum(p.stat().st_size for p in files),files=len(files),source_files=len(selected),source_scope='All tracked Python source, build/config/docs, final runtime examples/materials; historical large model binaries excluded')
(out/'artifact_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
(release/'SHA256SUMS-Porous.txt').write_text('\n'.join(f"{item['sha256']}  {item['file']}" for item in (software,source))+'\n',encoding='utf-8')
(out/'package_files_sha256.json').write_text(json.dumps({p.relative_to(bundle).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files},indent=2),encoding='utf-8')
print(json.dumps(manifest,indent=2),flush=True)
