import numpy as np
def speech(a,sr=8000,L=300):
    """Keep the spoken part: frames above the clip's own noise floor, at most L frames of 10 ms."""
    h=sr//100;n=len(a)//h
    if n<20:return a
    e=10*np.log10(np.mean(a[:n*h].reshape(n,h)**2,1)+1e-9);e=np.convolve(e,np.ones(7)/7,"same")
    lo,hi=np.percentile(e,15),np.percentile(e,97);on=np.where(e>lo+max(4,.4*(hi-lo)))[0]
    if not len(on):return a[:L*h]
    # join bursts less than 0.4 s apart, keep the loudest group
    g=np.split(on,np.where(np.diff(on)>40)[0]+1);b=max(g,key=lambda q:np.sum(10**(e[q]/10)))
    s,t=max(0,b[0]-12),min(n,b[-1]+13);return a[s*h:min(t,s+L)*h]
