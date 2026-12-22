from pathlib import Path
import importlib.metadata as md,json,shutil,sys
root=Path(__file__).resolve().parents[1];out=root/'build/third_party_licenses';out.mkdir(parents=True,exist_ok=True)
manifest=[]
for dist in md.distributions():
    name=dist.metadata['Name'];files=[]
    for f in dist.files or []:
        if any(key in str(f).lower() for key in ('license','copying','notice','copyright')):
            source=Path(dist.locate_file(f))
            if source.is_file() and source.stat().st_size<3000000:
                target=out/name/str(f).replace('..','_');target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target);files.append(str(target.relative_to(out)))
    manifest.append(dict(name=name,version=dist.version,license=dist.metadata.get('License-Expression') or dist.metadata.get('License'),files=files))
# CPython license supplied by the interpreter installation.
for candidate in (Path(sys.base_prefix)/'LICENSE.txt',Path(sys.base_prefix)/'LICENSE'):
    if candidate.is_file():shutil.copyfile(candidate,out/'CPython-LICENSE.txt');break
(out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
(root/'docs/release_v1/Porous').mkdir(parents=True,exist_ok=True)
(root/'docs/release_v1/Porous/build_dependency_inventory.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('Collected installed distribution notices:',len(manifest))
