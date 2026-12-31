from fixture import *
from unittest.mock import patch
import numpy as np
import desktop, anime4k, v4
rng=np.random.default_rng(52)
for shape in [(9,12),(166,181),(400,301)]:
    a=rng.integers(0,256,shape,np.uint8)
    normal=anime4k.run(a)
    with patch.object(anime4k,'mx',None):cpu=anime4k.run(a)
    delta=np.abs(cpu.astype('f')-normal)
    assert cpu.shape==(2*shape[0],2*shape[1])
    assert delta.max()<=1 and delta.mean()<.01
path=base/'含 中文的路径.png'
desktop.save_png(path,a)
assert np.array_equal(a,desktop.load_gray(path))
with patch.object(desktop,'WINDOWS',True),patch.object(v4,'run',side_effect=RuntimeError('no Vulkan')),patch.object(anime4k,'mx',None):
    notices=[]
    result=v4.prepare_scan(a,'periodic',notices.append)
    assert result.shape==a.shape and 'CPU' in notices[0]
    assert anime4k.run(result).shape==normal.shape
print('PASS: CPU residuals, tile edges, Unicode paths, GPU-unavailable fallback')
