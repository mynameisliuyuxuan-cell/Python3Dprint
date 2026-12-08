from pathlib import Path
import sys,json
sys.path.insert(0,r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\1117')
import image_relief as r
import torch,numpy as np
processor,model=r.depth_model()
image=r.read_image(Path(r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\0929\face.jpg'))
inputs=processor(images=r.preview_rgb(image),return_tensors='pt')
branch=model.neck.fusion_stage.layers[0].residual_layer1
calls=[]
hook=branch.register_forward_hook(lambda *args:calls.append(True))
with torch.inference_mode():
    first=model(**inputs).predicted_depth.clone()
    for parameter in branch.parameters():parameter.fill_(float('nan'))
    second=model(**inputs).predicted_depth
hook.remove()
assert not calls
assert torch.isfinite(first).all() and torch.isfinite(second).all()
torch.testing.assert_close(first,second,rtol=0,atol=0)
print('PASS: unused branch calls=0; changing all four parameters to NaN leaves output exactly identical',flush=True)
Path('depth_verification.json').write_text(json.dumps(dict(branch_calls=0,output_identical=True,finite=True,
    shape=list(first.shape),ignored='only stage0 residual_layer1 convolution1/2 weight/bias'),indent=2),encoding='utf-8')
