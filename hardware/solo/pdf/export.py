"""Render the Solo review PDFs with KiCad CLI 10 and PyMuPDF 1.26."""
import csv
import subprocess
import tempfile
from pathlib import Path
import fitz

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
NAVY=(.06,.18,.25)
TEAL=(.02,.40,.40)
LIGHT=(.89,.94,.94)
MM=72/25.4
def text(p,x,y,s,z=12,color=NAVY,face='helv'):
    p.insert_text((x,y),s,fontsize=z,color=color,fontname=face)

def page(doc,board,kind,sub,foot,w=1191,h=842):
    p=doc.new_page(width=w,height=h)
    name='共通基板' if board=='base' else '手配線基板'
    p.draw_rect((0,0,w,8),fill=TEAL,color=None)
    text(p,32,34,'CORTEX-M HIL    /    SOLO     +     '+board.upper(),13,TEAL,'hebo')
    text(p,32,70,name+'　'+kind,24,NAVY,'japan')
    text(p,w-296,63,sub,14,TEAL,'hebo')
    p.draw_line((32,h-49),(w-32,h-49),color=TEAL)
    text(p,32,h-24,foot,12,NAVY,'japan')
    text(p,w-68,h-24,'%02d'%len(doc),14,TEAL,'hebo')
    return p

def plot(file,board,mode,*args):
    subprocess.run(['kicad-cli',mode,'export','pdf',*args,'-o',str(file),
                    str(ROOT/board/(board+'.kicad_'+mode))],check=True)

def cell(p,src,rect,title,crop):
    x,y,r,b=rect
    p.draw_rect(rect,color=LIGHT,width=1)
    p.draw_rect((x,y,r,y+24),fill=LIGHT,color=None)
    text(p,x+10,y+17,title,12,NAVY,'hebo')
    p.show_pdf_page(fitz.Rect(x+3,y+27,r-3,b-3),src,0,clip=fitz.Rect(*(v*MM for v in crop)))

def schematics(doc,k,path):
    plot(path,k,'sch','--exclude-drawing-sheet','--exclude-pdf-property-popups','--no-background-color')
    src=fitz.open(path)
    names={'J1':'Pico signals','J6':'Instruments','J2':'Pico 2','J4A':'Logic 8 / D0-3','J4B':'Logic 8 / D4-7',
           'J5':'AD3 harness','SG1':'Scope ground','JPL':'SPI monitor','JPM1':'T3','JPM2':'P1','JPM3':'P2',
           'F1':'Fuse','JP5':'5V enable','J7':'Aux supply','JU':'UART','JI':'I2C','JS':'SPI','JM':'ADC',
           'JG':'GPIO','JL':'Logic 8','JW':'AWG','JD':'AD3 digital','SG2':'Scope ground','SG3':'Scope ground','J8':'5V out'}
    with (ROOT/k/(k+'.csv')).open() as f:
        refs=list(dict.fromkeys(row['Ref'] for row in csv.DictReader(f)))
    group1=['J1','J6','J2','J5'] if k=='base' else ['J1','J6','JG','JD']
    group2=[r for r in refs if r not in group1 and r[0] not in 'RC']
    for i,group in enumerate((group1,group2)):
        p=page(doc,k,'回路図　'+['主要コネクタ','接続端子・ジャンパ' if k=='base' else '手配線端子'][i],
               'SCHEMATIC    /    '+('01' if not i else '02'),
               '同名のネットは電気的に接続。図中の番号は端子番号で、実際の配置は基板図を参照。')
        for j,r in enumerate(group):
            a=refs.index(r)
            x,y=55.88+53.34*(a%10),25.4+127*(a//10)
            left=32+(j%4)*284
            top=94+224*(j//4)
            cell(p,src,(left,top,left+274,top+(214 if i else 660)),r+'    /    '+names[r],
                 (x-26,y-9,x+11,y+(24 if i else 104)))
    if k=='base':
        p=page(doc,k,'回路図　直列抵抗・フィルタ','SCHEMATIC    /    03',
               'R1～R22 は 0 Ω 実装。R23・R24 と C1～C3 は未実装。赤い交差線は未実装を示す。')
        for j,title in enumerate(['R1 - R9     /     SPI, UART, timer','R10 - R18     /     GPIO','R19 - R24, C1 - C3     /     GPIO, ADC, I2C']):
            x=60.96+j*114.3
            cell(p,src,(32+378*j,94,400+378*j,754),title,(x-31,209,x+31,371))
    src.close()

def boards(doc,k,path):
    height=99 if k=='base' else 50
    layers=[('F.Mask,F.Silkscreen','部品面とパッド','TOP   /   SILK + MASK'),('F.Cu','表面配線','L1   /   F.Cu'),
            ('In1.Cu','内層１　ＧＮＤ','L2   /   In1.Cu'),('In2.Cu','内層２　ＧＮＤ','L3   /   In2.Cu'),('B.Cu','裏面配線','L4   /   B.Cu')]
    for layer,jp,en in layers:
        args=['--mode-single','--layers',layer+',Edge.Cuts','--check-zones','--drill-shape-opt','2']
        if layer.startswith('F.Mask'):args+=['--black-and-white']
        plot(path,k,'pcb',*args)
        src=fitz.open(path)
        w,h=(842,1000) if k=='base' else (1191,800)
        p=page(doc,k,jp,en,'全層とも表面から透視。裏面は反転なし。拡大表示のため原寸印刷・製造には使用しない。',w,h)
        text(p,32,99,'99 x %d mm     /     4 layers     /     1.6 mm'%height,13,TEAL)
        p.show_pdf_page(fitz.Rect(27,113,w-27,h-58),src,0,clip=fitz.Rect(19*MM,19*MM,120*MM,(21+height)*MM))
        src.close()

with tempfile.TemporaryDirectory() as tmp:
    for label,fn in [('Schematics',schematics),('PCB',boards)]:
        doc=fitz.open()
        toc=[]
        for k in ['base','panel']:
            toc.append([1,('共通基板' if k=='base' else '手配線基板'),len(doc)+1])
            fn(doc,k,Path(tmp)/(k+'.pdf'))
        doc.set_toc(toc)
        doc.set_metadata({'title':'HIL Solo | '+label,'creator':'KiCad CLI / PyMuPDF'})
        doc.subset_fonts()
        doc.save(OUT/('HIL_Solo_'+label+'.pdf'),garbage=4,deflate=True)
        doc.close()
