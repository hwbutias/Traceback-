import pyarrow.parquet as pq,io,json,random,re,numpy as np,soundfile as sf,collections
from scipy.signal import butter,sosfilt,resample_poly
R=random.Random(7);N=np.random.default_rng(7)
def meaning(s):
    s=s.lower()
    if re.search(r"5 cedis",s):return"FIVE"
    if re.search(r"10 cedis",s):return"TEN"
    if s.startswith(("daabi daabi","dɛɛbi")) or s=="daabi":return"NO"
    if re.search(r"\b(aane|yiw)\b",s):return"YES"
    if s.startswith("me sika no aka"):return"BALANCE"
    if s in("boa me","me hia wo mmoa"):return"HELP"
    return"OTHER"
def phone(a):                                  # 300-3400 Hz, 8 kHz, 8-bit mu-law, 15 dB noise
    b=sosfilt(butter(4,[300,3400],"band",fs=16000,output="sos"),a);b=resample_poly(b,1,2)
    b=b+N.normal(0,np.sqrt(np.mean(b**2)/10**1.5)+1e-6,len(b));b=b/(np.abs(b).max()+1e-9)*.8
    m=np.round((np.sign(b)*np.log1p(255*np.abs(b))/np.log(256)+1)*127.5)/127.5-1
    return resample_poly(np.sign(m)*((256**np.abs(m))-1)/255,2,1)
rows=[]
for f in("as.parquet","ak.parquet"):
    for x in pq.read_table(f).to_pylist():
        p=x["audio_path"]["path"].split("/")[-1].split("-");rows.append(dict(d=f[:2],who=p[1],sex=re.sub(r".*Twi(Fm|M).*",r"\1",p[0]),text=x["transcription"],m=meaning(x["transcription"]),b=x["audio_path"]["bytes"]))
sp=sorted({r["who"] for r in rows});R.shuffle(sp);dev=set(sp[:len(sp)//3]);print(len(sp),"speakers")
want=dict(YES=32,NO=32,FIVE=22,TEN=22,BALANCE=22,HELP=22,OTHER=44);out=[]
for part in("dev","test"):
    for m,n in want.items():
        for d in("as","ak"):
            c=[r for r in rows if r["m"]==m and r["d"]==d and (r["who"] in dev)==(part=="dev")];R.shuffle(c)
            for r in c[:n//2 if part=="test" else n//4]:
                a,sr=sf.read(io.BytesIO(r["b"]));assert sr==16000 and a.ndim==1
                i=f"{part}{len(out):03d}";sf.write(f"wav/{i}.wav",a,16000);sf.write(f"wav/{i}_ph.wav",phone(a),16000)
                out.append({k:v for k,v in r.items() if k!="b"}|dict(id=i,part=part,sec=round(len(a)/16000,1)))
json.dump(out,open("clips.json","w"),ensure_ascii=False);print(collections.Counter((o["part"],o["m"]) for o in out),"test speakers",len({o["who"] for o in out if o["part"]=="test"}),sum(o["sec"] for o in out)/len(out))
