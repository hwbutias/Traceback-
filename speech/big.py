import sys;f=sys.argv[1];sys.argv=["x"]
exec(open("feats.py").read().split('if __name__')[0])
test={c["who"] for c in json.load(open("clips.json")) if c["part"]=="test"};r=random.Random(f);X,M,P,W,T,J=[],[],[],[],[],[]
for b in pq.ParquetFile(f+".parquet").iter_batches(200):
    for x in b.to_pylist():
        p=x["audio_path"]["path"].split("/")[-1];who=p.split("-")[1];m=meaning(x["transcription"])
        if who not in test or(m=="OTHER" and r.random()>.3):continue
        a,sr=sf.read(io.BytesIO(x["audio_path"]["bytes"]))
        if sr!=16000 or a.ndim>1 or len(a)<3200:continue
        for k,v in enumerate((a,phone(a))):X.append(mel(speech(resample_poly(v,1,2))));M.append(m);P.append(k);W.append(who);T.append(x["transcription"]);J.append(p)
o=np.empty(len(X),object);o[:]=X;np.savez("te/"+f.split("/")[-1]+".npz",X=o,M=M,P=P,W=W,T=T,J=J);print(f,len(X))
