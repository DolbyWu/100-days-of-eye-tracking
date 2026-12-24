"""Pack one in three portrait splats, retaining the original per-block quantizers."""
from pathlib import Path
from zipfile import ZipFile
from struct import pack
root=Path(__file__).resolve().parent
with ZipFile(root/'Assets/StreamingAssets/4sj_headshot.4dv') as z, z.open('00.c.ply') as s:
    header=[]
    for line in s:
        header.append(line.strip())
        if line.strip()==b'end_header': break
    assert b'element vertex 4978844' in header and b'element chunk 19449' in header
    bounds=s.read(19449*112)
    raw=memoryview(s.read(4978844*24))
    n=(4978844+2)//3
    with open(root/'demo/portrait.bin','wb') as f:
        f.write(pack('<II',n,len(bounds)//4+2))
        f.write(bounds)
        for i in range(0,len(raw),72):f.write(raw[i:i+24])
    print(n,(root/'demo/portrait.bin').stat().st_size)
