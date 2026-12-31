"""Run with the private Windows runtime. Uses synthetic data and no stored credentials."""
import os,sys,tempfile
from pathlib import Path
from io import BytesIO
if __name__!='__main__':raise RuntimeError('Run as a script')
with tempfile.TemporaryDirectory() as directory:
    os.environ['INKSHELF_COMMUNITY_HOME']=str(Path(directory)/'阅读测试')
    # A CRT dialog for a missing DLL would otherwise stall a headless installer.
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetErrorMode(0x0001|0x0002)
    import server as t
    import anime4k
    import numpy as np
    import desktop
    import title_language
    assert t.HOME==Path(directory)/'阅读测试'
    try:
        t.init(os.urandom(32))
        t.port=18771
        with t.app.test_client() as client:
            url='http://127.0.0.1:18771/'+t.key+'/'
            with client.get(url) as response:assert response.status_code==200
            assert client.get(url+'books').json['books']==[]
        assert title_language.simplify('測試')=='测试'
        page=np.arange(60*40,dtype=np.uint8).reshape(60,40)
        assert anime4k.run(page).shape==(120,80)
        f=t.HOME/'样本.png'
        desktop.save_png(f,page)
        assert np.array_equal(desktop.load_gray(f),page)
        source=t.ROOT/'samples/peak/sample.cbz'
        assert t.reader.render(source,1).width>1
        folder=t.HOME/'密文'
        folder.mkdir()
        obj=t.vault.Asset(folder,'sample.cbz')
        obj.put(BytesIO(source.read_bytes()))
        assert t.reader.render(obj,1).width>1
        from PIL import Image
        Image.new('L',(200,300),240).save(t.HOME/'C1.jpg')
        t.engine.publish(t.HOME,[dict(size=(200,300))],'C','读书测试',False)
        t.engine.validate(t.HOME/'读书测试.epub')
    finally:
        if t.index is not None:t.index.db.close()
        if hasattr(t,'instance'):t.instance.close()
    print('PASS: local service, catalog, reader, encrypted CBZ, CPU upscale, EPUBCheck')
