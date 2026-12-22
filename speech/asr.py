import sys,json,time,torch,soundfile as sf
from transformers import AutoProcessor,AutoModelForSpeechSeq2Seq,AutoModelForCTC
torch.set_num_threads(int(sys.argv[2]));d=sys.argv[1];lim=int(sys.argv[3]) if len(sys.argv)>3 else None
C=json.load(open("clips.json"))[:lim];ctc="mms" in d
P=AutoProcessor.from_pretrained(d);M=(AutoModelForCTC if ctc else AutoModelForSpeechSeq2Seq).from_pretrained(d).eval();out={}
J=sorted([(c["id"]+s) for s in("_ph","") for c in C],key=lambda j:sf.info(f"wav/{j}.wav").frames);t=time.time()
for k in range(0,len(J),8):
    A=[sf.read(f"wav/{j}.wav",dtype="float32")[0] for j in J[k:k+8]]
    with torch.inference_mode():
        if ctc:
            i=P(A,sampling_rate=16000,return_tensors="pt",padding=True);T=P.batch_decode(M(**i).logits.argmax(-1))
        else:
            i=P(A,sampling_rate=16000,return_tensors="pt");T=P.batch_decode(M.generate(i.input_features,max_new_tokens=24),skip_special_tokens=True)
    out.update(zip(J[k:k+8],T))
    if not lim:json.dump(out,open(d+".out.json","w"),ensure_ascii=False)
print(d,len(J),"clips",round(time.time()-t,1),"s")
if lim:
    for c in C:print(c["text"],"|",out[c["id"]],"|",out[c["id"]+"_ph"])
