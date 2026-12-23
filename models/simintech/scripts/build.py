"""Generate standalone XPRT with the coursework SimInTech SDK (see MANIFEST.md)."""
from fractions import Fraction as F
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
FREQ = (100, 500, 1000, 5000)
KP, KI, KD, TF = F('66.20'), F('51.40'), F('3.37'), F('0.52')/1000


def model_for(hz=None, pid=True):
    model = Model(endtime=12, step=1/10000 if hz else 1/100000)
    def add(name, kind, x, y, label, **props):
        return model.add(name, kind, position=(x,y), caption=label, **props)
    def weighted(name, inputs, weights, x, y, caption):
        add(name,'sum',x,y,caption,a=list(map(float,weights)))
        for port, source in enumerate(inputs):
            model.connect(source, name, port)
        return name

    add('r','step',64,240,'Уставка r',t=0,yk=1,y0=0)
    add('e','sum',240,240,'Ошибка e',a=[1,-1])
    model.connect('r','e')
    if hz:
        h=F(1,hz)
        a=(2*TF-h)/(2*TF+h)
        b=2*KD/(2*TF+h)
        c=KI*h/2
        for name,x,y,label in [('em',400,384,'Ошибка, k−1'),('im',592,64,'Интеграл, k−1'),
            ('dm',592,544,'Производная, k−1'),('x1',1248,96,'Состояние x1'),
            ('x2',1248,272,'Состояние x2'),('y',1248,448,'Угол y')]:
            add(name,'delay',x,y,label,tau=float(h),y0=0,u0=0,init_by_inputs=0,IsResetPort=0)
        model.connect('e','em')
        weighted('I',['im','e','em'],[1,c,c],576,160,'Интеграл I')
        weighted('D',['dm','e','em'],[a,b,-b],576,400,'Производная D')
        model.connect('I','im')
        model.connect('D','dm')
        weighted('u',['e','I','D'],[KP,1,1],808,240,'Управление u')
        states = [
            ('n1',['x1','u'],[1-100*h+5000*h*h,100*h-5000*h*h],'x1',96),
            ('n2',['x1','x2','u'],[25*h-F(3125,2)*h*h,1-25*h+F(625,2)*h*h,1250*h*h],'x2',272),
            ('n3',['x1','x2','y'],[F(65,8)*h*h,F(65,100)*h-F(65,8)*h*h,1],'y',448)]
        for name,inputs,weights,dst,y in states:
            weighted(name,inputs,weights,1056,y,'RK2 '+name[-1])
            model.connect(name,dst)
    else:
        if pid:
            add('P','gain',480,96,'Пропорциональная',a=float(KP))
            add('I','integrator',480,240,'Интегральная',k=float(KI),x0=0)
            add('D','transfer',480,400,'Производная с фильтром',b=[[0,float(KD)]],a=[[1,float(TF)]],y0=[[0]])
            for name in ('P','I','D'):
                model.connect('e',name)
            weighted('u',['P','I','D'],[1,1,1],720,240,'Управление u')
        else:
            add('u','gain',480,240,'Единичное усиление',a=1)
            model.connect('e','u')
        add('y','transfer',1024,240,'ЭМУ и привод по углу',a=[[0,1,.05,4/10000]],b=[[.65]],y0=[[0]])
        model.connect('u','y')
    model.connect('y','e',1)
    legends={}
    for name,entries,y,title in [('output',['r','y'],80,'Уставка и угол'),('error',['e'],272,'Ошибка'),('command',['u'],464,'Управление')]:
        add(name,'plot'+str(len(entries)),1584,y,title)
        for port,src in enumerate(entries):
            model.connect(src,name,port)
        model.configure_plot(name,x_range=(0,7 if not pid else .15),y_label=title)
        legends[name]=entries
    return model,legends


def generate():
    projects=ROOT/'native'/'sdk_inputs'
    projects.mkdir(exist_ok=True, parents=True)
    metadata={}
    cases=[('01_Baseline',None,False),('02_Continuous_PID',None,True)]
    cases += [(('03' if f==1000 else '04')+f'_RK2_{f}Hz',f,True) for f in FREQ]
    for name,hz,pid in cases:
        model,legends=model_for(hz,pid)
        path=projects/(name+'.xprt')
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(dir=projects) as tmp:
            staged=Path(tmp)/path.name
            save(model,staged,legends=legends)
            inspect(staged)
            staged.replace(path)
        spec=build_spec(model,legends)
        if not hz:
            # The MCP accepts first-order elements and integrators in this profile.
            blocks=spec['blocks']
            blocks[:]=[v for v in blocks if v['name']!='y']
            wires=spec['wires']
            wires[:]=[v for v in wires if v['destination']['block']!='y']
            def wire(src,dst):
                wires.append(dict(source=dict(block=src,port=0),destination=dict(block=dst,port=0)))
            for key,source,gain,period,x in [
                ('emu','u',10*5*10,.01,860),('motor','emu',1.30,.04,1040),
                ('y','motor',1/1000,None,1232)]:
                props=dict(k=gain,x0=0)
                if period:
                    props['T']=period
                blocks.append(dict(name=key,class_name='Инерционное звено 1-го порядка' if period else 'Интегратор',props=props,x=x,y=240))
                wire(source,key)
            if pid:
                # k*s/(T*s+1) is implemented as subtracting a low-pass state.
                item=next(v for v in blocks if v['name']=='D')
                item.update(class_name='Сумматор',props={'a':[float(KD/TF),float(-KD/TF)]})
                blocks.append(dict(name='low',class_name='Инерционное звено 1-го порядка',props=dict(k=1,T=float(TF),x0=0),x=440,y=560))
                wire('e','low')
                wires.append(dict(source=dict(block='low',port=0),destination=dict(block='D',port=1)))
        plan=dict(model=spec,experiment=dict(signals=[dict(block=n,port=0) for n in ('r','y','e','u')],sample_period=1/hz if hz else 1/10000))
        typed=ROOT/'scripts'/'mcp_models'
        typed.mkdir(exist_ok=True)
        (typed/(name+'.json')).write_text(json.dumps(plan,ensure_ascii=False,indent=2))
        metadata[name]=inspect(path)
        print(name,metadata[name],flush=True)
    (ROOT/'data'/'static_validation.json').write_text(json.dumps(metadata,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sdk_src',type=Path,help='knowledge/simintech-sdk/src')
    args=parser.parse_args()
    sys.path.insert(0,str(args.sdk_src.resolve()))
    from simintech_sdk import Model,save
    from simintech_sdk.validation import inspect
    from simintech_sdk.runner import build_spec
    generate()
