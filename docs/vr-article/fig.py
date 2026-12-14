import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib import font_manager
for f in font_manager.findSystemFonts(): 
    if 'Biolinum' in f or 'Libertine' in f: font_manager.fontManager.addfont(f)
import os,glob
for f in glob.glob(os.path.expanduser('~/.fonts/*.otf')): font_manager.fontManager.addfont(f)
plt.rcParams['font.family']='Libertinus Sans'
fig,ax=plt.subplots(figsize=(7.2,4.1),dpi=300)
ax.set_xlim(0,100);ax.set_ylim(0,58);ax.axis('off')
def box(x,y,w,h,t,fc='#eef2f7',ec='#34495e',fs=6.9,bold=False):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.4,rounding_size=1.2',fc=fc,ec=ec,lw=0.9))
    ax.text(x+w/2,y+h/2,t,ha='center',va='center',fontsize=fs,fontweight='bold' if bold else 'normal')
def arr(x1,y1,x2,y2,c='#34495e'):
    ax.annotate('',xy=(x2,y2),xytext=(x1,y1),arrowprops=dict(arrowstyle='-|>',color=c,lw=0.9))
ax.text(1,55.5,'Design time (instructor / course designer)',fontsize=7.6,fontweight='bold',color='#34495e')
box(1,43,17,9,'Learning outcomes\n(declarative / procedural\n/ metacognitive)')
box(22,43,17,9,'Constraints\n(budget, space,\ngroup size, LMS)')
box(43,43,23,9,'Mechanics × VR-type\nmatrix (Table 2)',fc='#dfe9f5',bold=True)
box(70,43,28,9,'Course configuration:\nVR type + core mechanic set\n+ feedback loop design')
arr(18.4,47.5,21.6,47.5); arr(39.4,47.5,42.6,47.5); arr(66.4,47.5,69.6,47.5)
ax.text(1,37.5,'Run time (AI layer, human-centred)',fontsize=7.6,fontweight='bold',color='#7a4b16')
O='#fbf1e4';B='#7a4b16'
box(1,22,20,11,'VR session telemetry\n(actions, errors, time,\nhints, head/hand pose,\ncomfort signals)',fc=O,ec=B)
box(26,22,21,11,'Learner model\n(knowledge state,\nplayer-type profile,\nengagement, fatigue)',fc=O,ec=B)
box(52,22,22,11,'Adaptation policy\n(difficulty, choice among\nmatrix-admissible\nmechanics, hint timing)',fc=O,ec=B)
box(79,22,19,11,'Delivery in VR\n(spatial cues, virtual\ntutor / conversational\nagent, rewards)',fc=O,ec=B)
arr(21.4,27.5,25.6,27.5,B); arr(47.4,27.5,51.6,27.5,B); arr(74.4,27.5,78.6,27.5,B)
ax.annotate('',xy=(11,21.2),xytext=(88,21.2),arrowprops=dict(arrowstyle='-|>',color=B,lw=0.9,connectionstyle='arc3,rad=-0.25'))
ax.text(50,10.0,'learner acts → new telemetry',fontsize=6.8,ha='center',color=B,style='italic')
arr(80,42.6,64,33.6)
ax.text(75,37.6,'admissible mechanic set',fontsize=6.6,color='#34495e',style='italic')
box(1,1.5,97,6.5,'Human oversight: instructor dashboard, explainable adaptation log, opt-out of competitive mechanics, privacy-preserving analytics in the LMS',fc='#f4f4f4',ec='#888888',fs=6.6)
plt.savefig('fig1.png',bbox_inches='tight',dpi=300)
