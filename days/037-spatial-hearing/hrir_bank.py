"""Generate a regular elevation by azimuth stereo impulse table from MIT compact.zip."""
import wave,io,zipfile,sys
import numpy as np
z=zipfile.ZipFile(sys.argv[1])
frames=[]
for el in range(-40,91,10):
    names=sorted([n for n in z.namelist() if n.startswith(f'elev{el}/H') and n.endswith('.wav')])
    angles=[int(n[-8:-5]) for n in names]
    row=[]
    for name in names:
        with wave.open(io.BytesIO(z.read(name))) as w:
            assert w.getframerate()==44100 and w.getnchannels()==2
            row.append(np.frombuffer(w.readframes(128),'<i2').reshape(-1,2).T.astype(float)/32768)
    bank=[]
    for az in range(0,181,5):
        idx=np.interp(az,angles,np.arange(len(angles)))
        f=idx%1
        h=(1-f)*row[int(idx)]+f*row[min(int(idx)+1,len(row)-1)]
        if az in (0,180):h[:]=h.mean(axis=0)
        bank.append(h/np.linalg.norm(h))
    frames.append(bank)
np.save('music/kemar_stereo.npy',np.asarray(frames,dtype=np.float32))
