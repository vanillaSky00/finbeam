import cv2, json, numpy as np, bench
XS=[-8,-4,0,4,8,12,16,20]; rows=[]
for y in [4,7,10,13]:
    for x in XS:
        d,_=bench.find_dot(cv2.imread(f'cal_{x}_{y}.jpg'))
        if d: rows.append((x,y,*d))
A=np.array(rows,float)
def feats(x,y): return np.stack([np.ones_like(x),x,y,x*y,x*x,y*y],-1)
keep=np.ones(len(A),bool)
for _ in range(3):
    F=feats(A[keep,0],A[keep,1]); cx=np.linalg.lstsq(F,A[keep,2],rcond=None)[0]; cy=np.linalg.lstsq(F,A[keep,3],rcond=None)[0]
    P=feats(A[:,0],A[:,1]); err=np.hypot(P@cx-A[:,2],P@cy-A[:,3]); keep=err<80
for r,e,k in zip(A,err,keep): print(r.astype(int),round(e),'' if k else 'OUTLIER')
print('median err',np.median(err[keep]))
json.dump({'cx':cx.tolist(),'cy':cy.tolist(),'x_range':[-8,20],'y_range':[4,13]},open('map.json','w'))
