import cv2,numpy as np
from app.orb import match
def test_orb():
    t=np.zeros((120,160,3),dtype=np.uint8);cv2.rectangle(t,(10,10),(150,110),(255,255,255),3);cv2.putText(t,'RPA',(25,75),cv2.FONT_HERSHEY_SIMPLEX,1.5,(255,255,255),3);s=np.zeros((400,600,3),dtype=np.uint8);s[140:260,220:380]=t;r=match(s,t,1000,.85,4);assert r['matched'];assert abs(r['centerX']-300)<20
