// node test_graph_layout.js <generated HTML>; geometry and SVG update checks.
const fs=require('node:fs'),assert=require('node:assert/strict');
const {context,payload}=require('./test_graph_model.js');
const page=fs.readFileSync(process.argv[2],'utf8');
const {models,cards}=payload(page);
const defaultColumns=Number(page.match(/id="nodes-per-row"[^>]*value="(\d+)"/)[1]);
assert.ok(models.full && models.simplified && models.expressions && models.combined);
assert.equal(context.layoutRows({nodes:[],edges:[],direction:'TB',minWidth:1800},3).width,1800,
    'A long hierarchy title remains inside the viewport after browser reflow');
// Overall height must shrink when the resized card sets the vertical extent.
// A shorter parallel card can shrink without changing that extent, especially LR.
for(const direction of ['TB','LR']){
    const tall={direction,nodes:[{id:'only',rank:0,kind:'call',w:330,h:200}],edges:[]};
    const short=structuredClone(tall);short.nodes[0].h=100;
    assert.ok(context.layoutRows(short,3).height<context.layoutRows(tall,3).height,'Reducing the extent-setting card reduces graph height');
}
for(const direction of ['TB','LR'])for(const columns of [1,3,6]){
    const data={direction,nodes:['source','a','b'].map((id,i)=>({id,rank:i?1:0,w:330,h:90})),
        edges:[['source','value','a','x',false],['source','value','b','x',false],
               ['source','other','a','y',false],['source','then','a','exec',true],
               ['source','then','b','exec',true],['source','else','b','exec',true]]};
    const paths=context.layoutRows(data,columns).edges.map(e=>e.path.split(' ')[0]);
    assert.equal(paths[0],paths[1],'Fan-out from one data pin shares its origin');
    assert.equal(paths[3],paths[4],'Fan-out from one execution pin shares its origin');
    assert.equal(new Set([paths[0],paths[2],paths[3],paths[5]]).size,4,'Distinct pins keep separate origins');
}
const branches={nodes:[['root',0],['aRight',1],['zLeft',1],['aChild',2],['zChild',2]].map(([id,rank])=>({id,rank,kind:id==='root'?'branch':'call',w:330,h:70})),
    edges:[['root','then','zLeft','exec',true],['root','else','aRight','exec',true],
           ['zLeft','then','aChild','exec',true],['aRight','then','zChild','exec',true],
           ['zLeft','result','zChild','value',false],['aRight','result','aChild','value',false]]};
const siblings={nodes:[['entry',0,330,70],['first',1,330,100],['last',2,330,70],
    ['aTarget',0,350,100],['zValue',0,330,80],['bTarget',1,330,80],['yValue',1,390,100]]
    .map(([id,rank,w,h])=>({id,rank,w,h})),edges:[['entry','then','first','exec',true],
    ['first','then','last','exec',true],['aTarget','value','first','target',false],
    ['zValue','value','first','Value',false],['bTarget','value','last','target',false],
    ['yValue','value','last','Value',false]]};
for(const direction of ['TB','LR'])for(const columns of [1,8,12]){
    const boxes=context.fragmentBoxes({...siblings,direction},columns),axis=direction==='TB'?'x':'y',size=direction==='TB'?'w':'h';
    for(const [value,target,action] of [['zValue','aTarget','entry'],['yValue','bTarget','first']]){
        assert.ok(boxes.get(value)[axis]+boxes.get(value)[size]<=boxes.get(target)[axis],'Sibling data sources follow consumer port order');
        assert.ok(boxes.get(target)[axis]+boxes.get(target)[size]<=boxes.get(action)[axis],'Both data sources stay before execution without crossing it');
    }
}
for(const columns of [2,3,6,12]){
    const result=context.layoutRows(branches,columns),b=result.boxes;
    assert.ok(b.get('zLeft').x<b.get('aRight').x,'then branch precedes else regardless of IDs');
    assert.ok(b.get('aChild').x<b.get('zChild').x,'execution parents take priority over crossed data dependencies');
}
for(const direction of ['TB','LR'])for(const columns of [1,3,8,12]){
    const data={direction,nodes:[],edges:[]};
    for(let i=0;i<13;i++){
        data.nodes.push({id:`event${i}`,rank:0,w:330,h:70+i},{id:`call${i}`,rank:1,w:330,h:170-i});
        data.edges.push([`event${i}`,'then',`call${i}`,'exec',true]);
    }
    const result=context.layoutRows(data,columns);
    for(const [source,,target] of data.edges){
        const a=result.boxes.get(source),b=result.boxes.get(target);
        if(direction==='TB'){assert.ok(Math.abs(a.x+a.w/2-b.x-b.w/2)<1e-7);assert.equal(b.y-a.y-a.h,110)}
        else{assert.ok(Math.abs(a.y+a.h/2-b.y-b.h/2)<1e-7);assert.equal(b.x-a.x-a.w,170)}
    }
}
// Entry arguments must stay on the data side of the execution chain,
// including a value shared between the condition and the return node.
for(const direction of ['TB','LR'])for(const shared of [true,false]){
    const axis=direction==='TB'?'x':'y',size=direction==='TB'?'w':'h';
    const nodes=[['entry',0],['first',1],['second',2],['branch',3],['result',4],['a',1],['b',2]]
        .map(([id,rank])=>({id,rank,w:330,h:100}));
    const edges=[['entry','then','first','exec',true],['first','then','second','exec',true],
        ['second','then','branch','exec',true],['branch','then','result','exec',true],
        ['entry','Start','a','left',false],['entry','End','a','right',false],
        ['a','value','b','value',false],['b','value','branch','condition',false]];
    if(shared)edges.push(['a','value','result','distance',false]);
    const boxes=context.fragmentBoxes({nodes,edges,direction},8);
    assert.equal(boxes.size,nodes.length);
    for(const [source,step] of [['a','first'],['b','second']])
        assert.ok(boxes.get(source)[axis]+boxes.get(source)[size]<=boxes.get(step)[axis]);
    if(!shared)assert.equal(boxes.get('a')[axis],boxes.get('b')[axis]);
}
// Unequal cards and a parallel data link shift the primary execution ports.
for(const direction of ['TB','LR']){
    const nodes=[['event',0,330,160],['action',1,460,90],['result',2,330,110]]
        .map(([id,rank,w,h])=>({id,rank,w,h}));
    const edges=[['event','value','action','value',false],['event','then','action','exec',true],
        ['action','then','result','exec',true]];
    const layout=context.layoutRows({nodes,edges,direction},8);
    for(const edge of layout.edges.slice(1)){
        const coords=edge.path.match(/-?\d+(?:\.\d+)?/g).map(Number);
        const axis=direction==='TB'?0:1;
        assert.ok(Math.abs(coords[axis]-coords.at(axis-2))<1e-6,'Primary pins stay aligned');
    }
}
for(const model of Object.values(models))for(const direction of ['TB','LR']){
    const original=JSON.stringify(model);
    for(const expanded of [true,false])for(const showEditor of model.editorNodes?[true,false]:[true]){
      const data=context.graphInput(model,direction,expanded,showEditor);
      if(!showEditor){
          assert.ok(data.nodes.every(n=>!model.editorNodes.includes(n.id)));
          assert.ok(data.edges.every(e=>!model.editorNodes.includes(e[0])));
      }
      for(const columns of [1,6,12,defaultColumns]){
        const result=context.layoutRows(data,columns);
        const markup=context.graphMarkup(model,cards,data,columns,expanded);
        const incoming=new Map(),outgoing=new Map();
        result.edges.forEach((edge,i)=>{
            const points=edge.path.match(/-?\d+(?:\.\d+)?/g).map(Number),e=data.edges[i];
            for(const [ports,id,x] of [[outgoing,e[0],points[data.direction==='LR'?1:0]],[incoming,e[2],points.at(data.direction==='LR'?-1:-2)]]){
                if(!ports.has(id))ports.set(id,[[],[]]);ports.get(id)[Number(e[4])].push(x);
            }
        });
        for(const [values,actions] of [...incoming.values(),...outgoing.values()]){
            if(values.length&&actions.length)assert.ok(Math.max(...values)<Math.min(...actions),'all data ports precede execution ports');
        }
        for(const n of data.nodes){
            const b=result.boxes.get(n.id);
            assert.ok(b.x>=0&&b.x+b.w<=result.width&&b.y+b.h<=result.height);
            assert.ok(markup.includes(`transform="translate(${b.x},${b.y})"`));
            assert.equal(b.h,expanded?n.h:n.compactH);
        }
        const boxes=[...result.boxes.values()];
        for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
            const a=boxes[i],b=boxes[j];
            assert.ok(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y,
                'Cards of different widths never overlap after reflow');
        }
      }
    }
    assert.equal(JSON.stringify(model),original);
}
console.log('Passed: fragment packing, alignment, adjustable width and compact cards.');
