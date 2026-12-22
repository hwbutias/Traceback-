# log-mels at 8 kHz (what a phone line carries), speakers of the scored test clips removed
import sys,io,re,json,numpy as np,pyarrow.parquet as pq,soundfile as sf,random
sys.argv=[sys.argv[0]]+sys.argv[1:]
src=open("prep.py").read().split("rows=[]")[0];exec(src)
import librosa
from trim import speech
MB=librosa.filters.mel(sr=8000,n_fft=256,n_mels=40,fmin=100,fmax=3800)
def mel(a8):
    a8=a8/(np.abs(a8).max()+1e-9)
    f=np.lib.stride_tricks.sliding_window_view(np.pad(a8,128),256)[::80]*np.hanning(256)
    return np.log(np.abs(np.fft.rfft(f))**2@MB.T+1e-6).astype("float16")
def cut(a):                                     # trim silence so short words fill the window
    e=librosa.effects.trim(a,top_db=28)[0];return e if len(e)>1600 else a
if __name__=="__main__":
    test={c["who"] for c in json.load(open("clips.json")) if c["part"]=="test"}
    f=sys.argv[1];r=random.Random(f);X,Y,W,T=[],[],[],[]
    for b in pq.ParquetFile(f"tr/{f}.parquet").iter_batches(200):
        for x in b.to_pylist():
            who=x["audio_path"]["path"].split("/")[-1].split("-")[1];m=meaning(x["transcription"])
            if who in test or (m=="OTHER" and r.random()>.3):continue
            a,sr=sf.read(io.BytesIO(x["audio_path"]["bytes"]))
            if sr!=16000 or a.ndim>1 or len(a)<3200:continue
            for v in(a,phone(a)):
                X.append(mel(speech(resample_poly(v,1,2))));Y.append(m);W.append(who);T.append(x["transcription"])
    o=np.empty(len(X),object);o[:]=X;np.savez(f"tr/{f}.npz",X=o,Y=Y,W=W,T=T);print(f,len(X))
