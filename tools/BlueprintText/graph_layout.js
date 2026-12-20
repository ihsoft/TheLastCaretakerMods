const TRACK_GAP=12;
const CARD_CLEARANCE=14;
function approachOffset(slot){return 36 + 24*slot}

// Output links fan out. Incoming links may merge near the destination pin.
// Reserve enough space for both the pin separation and the longest approach.
function sizeCards(nodes, edges, direction, expanded) {
    const cards = new Map(nodes.map(n => [n.id, {...n, inputClearance:0}]));
    for (const endpoint of [0,2]) {
        const ports = new Map(nodes.map(n => [n.id, new Map()]));
        for (const edge of edges) {
            const pins = ports.get(edge[endpoint]), pin = edge[endpoint+1];
            pins.set(pin, (pins.get(pin)||0) + Number(edge[4]));
        }
        for (const [id,pins] of ports) {
            const counts = [...pins.values()].filter(Boolean);
            if (!counts.length) continue;
            const n = cards.get(id), maxLinks = Math.max(...counts);
            if (endpoint === 2) n.inputClearance = CARD_CLEARANCE + approachOffset(maxLinks-1);
            const lanes = endpoint === 0 ? maxLinks : 1;
            if (counts.length === 1 && lanes === 1) continue;
            const span = TRACK_GAP * lanes * (pins.size+1);
            if (direction === 'TB') n.w = Math.max(n.w, span);
            else {
                n.h = Math.max(n.h, span);
                n.compactH = Math.max(n.compactH, span);
            }
        }
    }
    if (!expanded) for (const n of cards.values()) n.h = n.compactH;
    return [...cards.values()];
}

function normalizeColumns(value){
    const number=Number(value);
    return Number.isFinite(number)&&String(value).trim()!==''?Math.max(1,Math.min(12,Math.round(number))):8;
}
function compareKeys(a,b){
    for(let i=0;i<a.length;i++){if(a[i]<b[i])return -1;if(a[i]>b[i])return 1}return 0;
}
function pinOrder(pin){
    return [({'then':0,'else':1,'LoopBody':0,'Completed':1}[pin]??2),pin.replace(/\d+/g,n=>n.padStart(12,'0'))];
}
function portFractions(nodes,edges){
    return [[0,1],[2,3]].map(([endpoint,pin])=>{
        const ports=new Map(nodes.map(n=>[n.id,new Map()]));
        for(const e of edges)ports.get(e[endpoint]).set(e[pin],[Number(e[4]),...pinOrder(e[pin])]);
        return new Map([...ports].map(([id,values])=>[id,new Map([...values].sort((a,b)=>compareKeys(a[1],b[1]))
            .map(([p],i)=>[p,(i+1)/(values.size+1)]))]));
    });
}
function segmentsCross(a,b,c,d){
    const turn=(p,q,r)=>(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);
    return turn(a,b,c)*turn(a,b,d)<-1e-7&&turn(c,d,a)*turn(c,d,b)<-1e-7;
}
function fragmentBoxes(data,columns){
    const {nodes,edges}=data,horizontal=data.direction==='LR',by=new Map(nodes.map(n=>[n.id,n]));
    const incoming=new Map(nodes.map(n=>[n.id,[]])),outgoing=new Map(nodes.map(n=>[n.id,[]])),adjacent=new Map(nodes.map(n=>[n.id,[]]));
    edges.forEach((e,i)=>{outgoing.get(e[0]).push(i);incoming.get(e[2]).push(i);adjacent.get(e[0]).push(e[2]);adjacent.get(e[2]).push(e[0])});
    const [outputs,inputs]=portFractions(nodes,edges);
    const rankSpans=edges.map(e=>[Math.min(by.get(e[0]).rank,by.get(e[2]).rank),Math.max(by.get(e[0]).rank,by.get(e[2]).rank)]);
    const cross=n=>by.get(n)[horizontal?'h':'w'],flow=n=>by.get(n)[horizontal?'w':'h'];
    const delta=e=>cross(e[0])*outputs.get(e[0]).get(e[1])-cross(e[2])*inputs.get(e[2]).get(e[3]);
    const forward=i=>edges[i][4]&&by.get(edges[i][0]).rank<by.get(edges[i][2]).rank;
    const edgeKey=i=>[edges[i][0],...pinOrder(edges[i][1]),edges[i][2],edges[i][3]];
    const primary=map=>new Map([...map].map(([n,indices])=>[n,indices.filter(forward).sort((a,b)=>compareKeys(edgeKey(a),edgeKey(b)))[0]??null]));
    const primaryIn=primary(incoming),primaryOut=primary(outgoing),seen=new Set(),components=[];
    const executionNodes=new Set(nodes.filter(n=>[...incoming.get(n.id),...outgoing.get(n.id)].some(i=>edges[i][4])).map(n=>n.id));
    const dataIn=new Map();
    for(const n of by.keys()){
        const sources=new Set(incoming.get(n).map(i=>edges[i][0]).filter(s=>!executionNodes.has(s)));
        if(!executionNodes.has(n)&&sources.size===1&&incoming.get(n).every(i=>sources.has(edges[i][0]))){
            const source=[...sources][0],targets=new Set(outgoing.get(source).map(i=>edges[i][2]));
            if(by.get(source).rank<by.get(n).rank&&targets.size===1&&targets.has(n))
                dataIn.set(n,incoming.get(n).filter(i=>edges[i][0]===source).sort((a,b)=>compareKeys(edgeKey(a),edgeKey(b)))[0]);
        }
    }
    for(const root of [...by.keys()].sort()){
        if(seen.has(root))continue;
        const pending=[root],component=[];seen.add(root);
        while(pending.length){const n=pending.pop();component.push(n);for(const other of [...adjacent.get(n)].sort())if(!seen.has(other)){seen.add(other);pending.push(other)}}
        components.push(component);
    }
    const boxes=new Map(),rowWidth=columns*390-60;
    let shelfX=40,shelfY=240,shelfHeight=0;
    for(const component of components){
        const ordered=[...component].sort((a,b)=>compareKeys([by.get(a).rank,a],[by.get(b).rank,b]));
        const chainOf=new Map(),offsets=new Map(),chains=[];
        for(const n of ordered){
            const i=executionNodes.has(n)?primaryIn.get(n):(dataIn.get(n)??null);
            if(i!==null&&(!executionNodes.has(n)||primaryOut.get(edges[i][0])===i)){const source=edges[i][0];chainOf.set(n,chainOf.get(source));offsets.set(n,offsets.get(source)+delta(edges[i]))}
            else{chainOf.set(n,chains.length);offsets.set(n,0);chains.push([])}
            chains[chainOf.get(n)].push(n);
        }
        const isExec=chain=>executionNodes.has(chain[0]);
        const chainKey=chain=>{
            const execution=isExec(chain),root=chain[0],i=primaryIn.get(root);
            if(!execution){
                const uses=chain.flatMap(n=>outgoing.get(n).map(j=>edges[j]).filter(e=>!chain.includes(e[2])));
                const consumers=new Set(uses.map(e=>e[2]));
                const anchor=consumers.size===1?[[...consumers][0],-Math.max(...uses.map(e=>inputs.get(e[2]).get(e[3])))]:[root,0];
                return [1,-by.get(chain.at(-1)).rank,...anchor,root];
            }
            return [0,by.get(root).rank,...(i===null?[root,-1,'','','']:edgeKey(i)),root];
        };
        let occupied=new Map();const placed=new Map();
        const componentEdges=component.flatMap(n=>outgoing.get(n));
        const orderedChains=[...chains].sort((a,b)=>compareKeys(chainKey(a),chainKey(b)));
        const schedule=[...orderedChains.map(chain=>[chain,false]),...[0,1].flatMap(()=>orderedChains.filter(chain=>!isExec(chain)).map(chain=>[chain,true]))];
        for(const [chain,refine] of schedule){
            const previous=refine?placed.get(chain[0])-offsets.get(chain[0]):null;
            if(refine){
                for(const n of chain)placed.delete(n);
                occupied=new Map();for(const [n,position] of placed){const rank=by.get(n).rank;if(!occupied.has(rank))occupied.set(rank,[]);occupied.get(rank).push([position,position+cross(n)])}
            }
            const incomingAnchors=[],outgoingAnchors=[];
            for(const n of chain){
                for(const i of incoming.get(n)){const e=edges[i];if(placed.has(e[0]))incomingAnchors.push([e[4],placed.get(e[0])+delta(e)-offsets.get(n)])}
                for(const i of outgoing.get(n)){const e=edges[i];if(placed.has(e[2]))outgoingAnchors.push([e[4],placed.get(e[2])-delta(e)-offsets.get(n)])}
            }
            const execution=isExec(chain),anchors=execution?(incomingAnchors.length?incomingAnchors:outgoingAnchors):(outgoingAnchors.length?outgoingAnchors:incomingAnchors);
            const executionAnchors=anchors.filter(a=>a[0]);
            const preferred=(executionAnchors.length?executionAnchors:anchors).map(a=>a[1]).sort((a,b)=>a-b);
            const desired=preferred.length?preferred[Math.floor((preferred.length-1)/2)]:0,forbidden=[];
            for(const n of chain)for(const [lo,hi] of occupied.get(by.get(n).rank)||[])forbidden.push([lo-offsets.get(n)-cross(n)-60,hi-offsets.get(n)+60]);
            const candidates=[desired,...forbidden.flat(),...(refine?[previous]:[]),...(execution?[]:[...incomingAnchors,...outgoingAnchors].map(a=>a[1]))].filter(v=>(!execution||v>=desired)&&forbidden.every(([lo,hi])=>v<=lo+1e-7||v>=hi-1e-7));
            const available=new Set([...placed.keys(),...chain]);
            const incident=[...new Set(chain.flatMap(n=>[...incoming.get(n),...outgoing.get(n)]).filter(i=>available.has(edges[i][0])&&available.has(edges[i][2])))].sort((a,b)=>a-b);
            const incidentSet=new Set(incident);
            const comparisons=incident.flatMap(i=>componentEdges.filter(j=>j!==i&&(!incidentSet.has(j)||i<j)
                &&available.has(edges[j][0])&&available.has(edges[j][2])
                &&Math.max(rankSpans[i][0],rankSpans[j][0])<=Math.min(rankSpans[i][1],rankSpans[j][1])).map(j=>[i,j]));
            const comparisonEdges=[...new Set(comparisons.flat())].sort((a,b)=>a-b);
            const cost=value=>{
                if(execution)return [Math.abs(value-desired),value];
                const position=n=>placed.has(n)?placed.get(n):value+offsets.get(n);
                const endpoints=e=>[[by.get(e[0]).rank,position(e[0])+cross(e[0])*outputs.get(e[0]).get(e[1])],
                    [by.get(e[2]).rank,position(e[2])+cross(e[2])*inputs.get(e[2]).get(e[3])]];
                let crossings=0;
                const points=new Map(comparisonEdges.map(i=>[i,endpoints(edges[i])]));
                for(const [i,j] of comparisons)if(segmentsCross(...points.get(i),...points.get(j)))
                    crossings+=edges[i][4]||edges[j][4]?390:195;
                const distance=values=>values.reduce((sum,[,v])=>sum+Math.abs(value-v),0)/Math.max(1,values.length);
                const score=(refine?[...incomingAnchors,...outgoingAnchors].reduce((sum,[,v])=>sum+Math.abs(value-v),0):2*distance(outgoingAnchors)+distance(incomingAnchors))+crossings;
                return [Math.round(score*1e6)/1e6,Math.abs(value-(refine?previous:desired)),value];
            };
            const costs=new Map(candidates.map(v=>[v,cost(v)]));
            candidates.sort((a,b)=>compareKeys(costs.get(a),costs.get(b)));
            const shift=candidates[0];
            for(const n of chain){const rank=by.get(n).rank;placed.set(n,shift+offsets.get(n));if(!occupied.has(rank))occupied.set(rank,[]);occupied.get(rank).push([placed.get(n),placed.get(n)+cross(n)])}
        }
        const main=new Map();let cursor=0;
        for(const rank of [...new Set(component.map(n=>by.get(n).rank))].sort((a,b)=>a-b)){
            const members=component.filter(n=>by.get(n).rank===rank),gap=horizontal?170:110;
            cursor+=Math.max(0,Math.max(...members.map(n=>by.get(n).inputClearance||0))-gap);
            main.set(rank,cursor);cursor+=Math.max(...members.map(flow))+gap;
        }
        const minimum=Math.min(...placed.values());
        const local=new Map(component.map(n=>[n,horizontal?[main.get(by.get(n).rank),placed.get(n)-minimum]:[placed.get(n)-minimum,main.get(by.get(n).rank)]]));
        const margin=component.some(n=>outgoing.get(n).some(i=>by.get(edges[i][0]).rank>=by.get(edges[i][2]).rank))?80:0;
        const width=Math.max(...component.map(n=>local.get(n)[0]+by.get(n).w))+2*margin,height=Math.max(...component.map(n=>local.get(n)[1]+by.get(n).h))+2*margin;
        if(shelfX>40&&shelfX-40+width>rowWidth){shelfX=40;shelfY+=shelfHeight+110;shelfHeight=0}
        for(const [n,[x,y]] of local)boxes.set(n,{x:x+shelfX+margin,y:y+shelfY+margin,w:by.get(n).w,h:by.get(n).h,kind:by.get(n).kind});
        shelfX+=width+60;shelfHeight=Math.max(shelfHeight,height);
    }
    return boxes;
}
// Only execution links need to avoid cards.
function segmentClear(a,b,rects){
    return !rects.some(([l,t,r,d])=>a[0]===b[0]
        ?l<a[0]&&a[0]<r&&Math.max(Math.min(a[1],b[1]),t)<Math.min(Math.max(a[1],b[1]),d)
        :t<a[1]&&a[1]<d&&Math.max(Math.min(a[0],b[0]),l)<Math.min(Math.max(a[0],b[0]),r));
}
function simplifyRoute(points){
    const result=[];
    for(const p of points){
        if(result.length&&result.at(-1)[0]===p[0]&&result.at(-1)[1]===p[1])continue;
        while(result.length>=2&&((result.at(-2)[0]===result.at(-1)[0]&&result.at(-1)[0]===p[0])||
            (result.at(-2)[1]===result.at(-1)[1]&&result.at(-1)[1]===p[1])))result.pop();
        result.push(p);
    }
    return result;
}
function tracksClear(a,b,tracks,destination=null,merge=null){
    if(a[0]!==b[0]&&a[1]!==b[1])return true; // Immediate fan-out, no shared run.
    const axis=a[0]===b[0]?0:1,along=1-axis;
    for(const [c,d,other] of tracks){
        if(c[axis]!==d[axis]||Math.abs(a[axis]-c[axis])>=TRACK_GAP-1e-7)continue;
        const lo=Math.max(Math.min(a[along],b[along]),Math.min(c[along],d[along]));
        const hi=Math.min(Math.max(a[along],b[along]),Math.max(c[along],d[along]));
        if(hi-lo<=1e-7)continue;
        if(merge&&other===destination&&Math.abs(a[axis]-c[axis])<1e-7&&Math.abs(a[axis]-merge[0][axis])<1e-7&&
            Math.abs(merge[0][axis]-merge[1][axis])<1e-7&&lo>=Math.min(merge[0][along],merge[1][along])-1e-7&&
            hi<=Math.max(merge[0][along],merge[1][along])+1e-7)continue;
        return false;
    }
    return true;
}
function orthogonalRoute(start,end,rects,tracks=[],destination=null,merge=null){
    const xs=[...new Set([start[0],end[0],...rects.flatMap(r=>[r[0],r[2]]),
        ...tracks.filter(([a,b])=>a[0]===b[0]).flatMap(([a])=>[a[0]-TRACK_GAP,a[0]+TRACK_GAP])])].sort((a,b)=>a-b);
    const ys=[...new Set([start[1],end[1],...rects.flatMap(r=>[r[1],r[3]]),
        ...tracks.filter(([a,b])=>a[1]===b[1]).flatMap(([a])=>[a[1]-TRACK_GAP,a[1]+TRACK_GAP])])].sort((a,b)=>a-b);
    const clear=(a,b)=>segmentClear(a,b,rects)&&tracksClear(a,b,tracks,destination,merge);
    const length=(a,b)=>Math.abs(a[0]-b[0])+Math.abs(a[1]-b[1]);
    const candidates=[[start,[start[0],end[1]],end],[start,[end[0],start[1]],end],
        ...ys.map(y=>[start,[start[0],y],[end[0],y],end]),...xs.map(x=>[start,[x,start[1]],[x,end[1]],end])].map(simplifyRoute);
    const metric=value=>Math.round(value*1e6)/1e6;
    const score=p=>metric(p.slice(1).reduce((total,b,i)=>total+length(p[i],b),0)+18*(p.length-2));
    candidates.sort((a,b)=>score(a)-score(b));
    for(const p of candidates)if(p.slice(1).every((b,i)=>clear(p[i],b)))return p;
    // Binary heap with insertion-order tie breaking matches Python's A* queue.
    const heap=[],less=(a,b)=>a.priority<b.priority||(a.priority===b.priority&&a.serial<b.serial);
    function push(item){heap.push(item);let i=heap.length-1;while(i){const p=(i-1)>>1;if(!less(heap[i],heap[p]))break;[heap[i],heap[p]]=[heap[p],heap[i]];i=p}}
    function pop(){const item=heap[0],last=heap.pop();if(heap.length){heap[0]=last;let i=0;while(true){let c=i*2+1;if(c>=heap.length)break;if(c+1<heap.length&&less(heap[c+1],heap[c]))c++;if(!less(heap[c],heap[i]))break;[heap[i],heap[c]]=[heap[c],heap[i]];i=c}}return item}
    const origin=[xs.indexOf(start[0]),ys.indexOf(start[1]),-1],target=[xs.indexOf(end[0]),ys.indexOf(end[1])];
    const key=s=>s.join(','),costs=new Map([[key(origin),0]]),parents=new Map();let serial=0;
    push({priority:0,serial:serial++,cost:0,state:origin});
    while(heap.length){
        const {cost,state}=pop();if(cost!==costs.get(key(state)))continue;
        const [x,y,direction]=state;
        if(x===target[0]&&y===target[1]){const p=[];let s=state;while(s){p.push([xs[s[0]],ys[s[1]]]);s=parents.get(key(s))}return simplifyRoute(p.reverse())}
        for(const [nx,ny,axis] of [[x+1,y,0],[x,y+1,1],[x-1,y,0],[x,y-1,1]]){
            if(nx<0||nx>=xs.length||ny<0||ny>=ys.length)continue;
            const a=[xs[x],ys[y]],b=[xs[nx],ys[ny]];if(!clear(a,b))continue;
            const value=metric(cost+length(a,b)+(direction===-1||direction===axis?0:18)),other=[nx,ny,axis];
            if(value<(costs.get(key(other))??Infinity)){costs.set(key(other),value);parents.set(key(other),state);push({priority:metric(value+length(b,end)),serial:serial++,cost:value,state:other})}
        }
    }
    throw new Error('No free corridor between graph ports');
}
function roundedPath(points){
    let path=`M${points[0][0]},${points[0][1]}`;
    for(let i=1;i<points.length-1;i++){
        const [a,b,c]=points.slice(i-1,i+2),incoming=Math.abs(a[0]-b[0])+Math.abs(a[1]-b[1]),outgoing=Math.abs(b[0]-c[0])+Math.abs(b[1]-c[1]);
        const radius=Math.min(6,incoming/2,outgoing/2);
        const p=[b[0]+(a[0]-b[0])*radius/incoming,b[1]+(a[1]-b[1])*radius/incoming];
        const q=[b[0]+(c[0]-b[0])*radius/outgoing,b[1]+(c[1]-b[1])*radius/outgoing];
        path+=` L${p[0]},${p[1]} Q${b[0]},${b[1]} ${q[0]},${q[1]}`;
    }
    return path+` L${points.at(-1)[0]},${points.at(-1)[1]}`;
}
function feedbackLabel(start,end,boxes,horizontal,lane){
    const outside=Math.max(...[...boxes.values()].map(b=>horizontal?b.y+b.h:b.x+b.w))+48+24*lane;
    return horizontal?{x:(start[0]+end[0])/2,y:outside-8}:{x:outside+10,y:(start[1]+end[1])/2};
}
function dataPath(start,end,boxes,source,target,horizontal){
    const [sx,sy]=start,[ex,ey]=end,bend=Math.max(35,(horizontal?ex-sx:ey-sy)/2);
    const controls=horizontal?[start,[sx+bend,sy],[ex-bend,ey],end]:[start,[sx,sy+bend],[ex,ey-bend],end];
    if(source===target){
        const b=boxes.get(source);
        controls[1]=horizontal?[sx+40,b.y+b.h+55]:[b.x+b.w+55,sy+40];
        controls[2]=horizontal?[ex-40,b.y+b.h+55]:[b.x+b.w+55,ey-40];
    }
    return `M${sx},${sy} C${controls[1][0]},${controls[1][1]} ${controls[2][0]},${controls[2][1]} ${ex},${ey}`;
}
function routePaths(boxes,edges,outputs,inputs,horizontal,returns,exits){
    const ports=new Map(),groups=new Map(),sources=new Map(),offsets=new Map();
    const destination=e=>JSON.stringify([e[2],e[3]]);
    edges.forEach((e,i)=>{
        const [source,output,target,pin,execution]=e,a=boxes.get(source),b=boxes.get(target);
        const start=horizontal?[a.x+a.w,a.y+a.h*outputs.get(source).get(output)]:[a.x+a.w*outputs.get(source).get(output),a.y+a.h];
        const end=horizontal?[b.x,b.y+b.h*inputs.get(target).get(pin)]:[b.x+b.w*inputs.get(target).get(pin),b.y];
        ports.set(i,[start,end]);
        if(execution){
            const key=destination(e),from=JSON.stringify([source,output]);
            if(!groups.has(key))groups.set(key,[]);groups.get(key).push(i);
            if(!sources.has(from))sources.set(from,[]);sources.get(from).push(i);
        }
    });
    const departures=new Map();
    for(const members of sources.values())members.forEach((i,slot)=>departures.set(i,TRACK_GAP*(slot-(members.length-1)/2)));
    for(const members of groups.values()){
        const allReturns=members.every(i=>returns.has(i)),flow=i=>ports.get(i)[0][horizontal?0:1]*(allReturns?1:-1);
        [...members].sort((a,b)=>Number(returns.has(a))-Number(returns.has(b))||flow(a)-flow(b)||a-b)
            .forEach((i,slot)=>offsets.set(i,approachOffset(slot)));
    }
    const merges=new Map(),joins=new Map();
    for(const [key,members] of groups){
        const end=ports.get(members[0])[1],distance=Math.max(...members.map(i=>offsets.get(i)));
        const merge=horizontal?[end[0]-distance,end[1]]:[end[0],end[1]-distance];
        merges.set(key,members.length>1?[merge,end]:null);
    }
    const rects=[...boxes.values()].map(b=>[b.x-CARD_CLEARANCE,b.y-CARD_CLEARANCE,b.x+b.w+CARD_CLEARANCE,b.y+b.h+CARD_CLEARANCE]),tracks=[],paths=new Map(),approaches=new Map();
    const portTracks=[];
    for(const [i,offset] of offsets){
        const [start,end]=ports.get(i),leave=horizontal?[start[0]+36,start[1]+departures.get(i)]:[start[0]+departures.get(i),start[1]+36];
        // Reserve the parallel lane, not the diagonal from the shared pin.
        const laneStart=horizontal?[start[0],leave[1]]:[leave[0],start[1]];
        const enter=horizontal?[end[0]-offset-TRACK_GAP,end[1]]:[end[0],end[1]-offset-TRACK_GAP],key=destination(edges[i]);
        portTracks.push([i,laneStart,leave,key],[i,enter,end,key]);
    }
    const length=i=>{const [a,b]=ports.get(i);return Math.abs(a[0]-b[0])+Math.abs(a[1]-b[1])};
    const order=edges.flatMap((e,i)=>e[4]?[i]:[]).sort((a,b)=>Number(returns.has(a))-Number(returns.has(b))||length(a)-length(b)||a-b);
    for(const i of order){
        const [start,end]=ports.get(i),[sx,sy]=start,[ex,ey]=end;
        const leave=horizontal?[sx+24,sy+departures.get(i)]:[sx+departures.get(i),sy+24],enter=horizontal?[ex-offsets.get(i),ey]:[ex,ey-offsets.get(i)];
        const key=destination(edges[i]),merge=merges.get(key);
        const occupied=[...tracks,...portTracks.filter(([j])=>j!==i&&!paths.has(j)).map(([,a,b,k])=>[a,b,k])];
        const route=(a,b)=>orthogonalRoute(a,b,rects,occupied,key,merge);
        let middle;
        if(returns.has(i)){
            const label=feedbackLabel(start,end,boxes,horizontal,returns.get(i));
            const a=horizontal?[leave[0],label.y+8]:[label.x-10,leave[1]],b=horizontal?[enter[0],label.y+8]:[label.x-10,enter[1]];
            middle=[...route(leave,a),...route(a,b).slice(1),...route(b,enter).slice(1)];
        }else middle=route(leave,enter);
        const points=simplifyRoute([start,...middle,end]);
        if(!points.slice(1).every((b,j)=>tracksClear(points[j],b,tracks,key,merge)))throw new Error('Execution port corridor is occupied: '+JSON.stringify(edges[i]));
        paths.set(i,roundedPath(points));
        approaches.set(i,points.at(-2));
        points.slice(1).forEach((b,j)=>tracks.push([points[j],b,key]));
    }
    for(const members of groups.values()){
        const byPosition=new Map();
        for(const i of members){const key=JSON.stringify(approaches.get(i));if(!byPosition.has(key))byPosition.set(key,[]);byPosition.get(key).push(i)}
        const first=Math.min(...members.map(i=>approaches.get(i)[horizontal?0:1]));
        for(const incoming of byPosition.values()){
            const p=approaches.get(incoming[0]);
            if(incoming.length>1||p[horizontal?0:1]>first)joins.set(incoming[0],{x:p[0],y:p[1]});
        }
    }
    edges.forEach((e,i)=>{if(!e[4])paths.set(i,dataPath(...ports.get(i),boxes,e[0],e[2],horizontal))});
    return {paths,joins};
}
function layoutRows(data, columns) {
    columns=normalizeColumns(columns);
    const horizontal=data.direction==='LR';
    const boxes=fragmentBoxes(data,columns),[outputFractions,inputFractions]=portFractions(data.nodes,data.edges);
    const exits=data.breakEdges||[],loops=new Map((data.loopEdges||[]).map((i,lane)=>[i,lane])),returns=new Map(loops);
    exits.forEach((i,lane)=>returns.set(i,loops.size+lane));
    const first=new Map();
    for(const i of exits){const target=data.edges[i][2];if(!first.has(target))first.set(target,i)}
    const routed=routePaths(boxes,data.edges,outputFractions,inputFractions,horizontal,returns,exits);
    const edges=data.edges.map((e,i)=>{
        const [source,output,target,,execution]=e,a=boxes.get(source),b=boxes.get(target);
        const sourceFraction=outputFractions.get(source).get(output),targetFraction=inputFractions.get(target).get(e[3]);
        const sx=horizontal?a.x+a.w:a.x+a.w*sourceFraction,
              sy=horizontal?a.y+a.h*sourceFraction:a.y+a.h;
        const ex=horizontal?b.x:b.x+b.w*targetFraction,
              ey=horizontal?b.y+b.h*targetFraction:b.y;
        const lane=returns.get(i)??null,path=routed.paths.get(i);
        return {path,label:execution?(horizontal?{x:sx+10,y:sy-7}:{x:sx,y:sy+13}):null,
                join:routed.joins.get(i)||null,
                targetLabel:first.get(target)===i?(horizontal?{x:ex-10,y:ey-8}:{x:ex+8,y:ey-8}):null,
                feedback:!loops.has(i)?null:feedbackLabel([sx,sy],[ex,ey],boxes,horizontal,lane)};
    });
    return {columns,boxes,edges,width:Math.max(950,data.minWidth||0,...[...boxes.values()].map(b=>b.x+b.w+80))+(returns.size&&!horizontal?160+24*returns.size:0),
            height:Math.max(240,...[...boxes.values()].map(b=>b.y+b.h))+90+(horizontal?24*returns.size:0)};
}
