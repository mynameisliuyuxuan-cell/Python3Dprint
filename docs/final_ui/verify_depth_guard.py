import sys
from unittest.mock import patch
sys.path.insert(0,r'C:\Users\刘雨轩\PycharmProjects\Python3Dprint\1117')
import image_relief as r
for info in ({'missing_keys':['head.head.0.weight']},
             {'mismatched_keys':['active_tensor']},
             {'unexpected_keys':['unknown_tensor']}):
    with patch('transformers.AutoImageProcessor.from_pretrained',return_value=object()), \
         patch('transformers.DPTForDepthEstimation.from_pretrained',return_value=(object(),info)):
        try:r.depth_model.__wrapped__()
        except RuntimeError:pass
        else:raise AssertionError('An active weight problem was silently accepted')
print('PASS: missing active, mismatched and unexpected weights rejected')
