// Sale history from completed, reliable observations. Failed targets remain gaps.
(() => {
  const el = id => document.getElementById(id);
  const colors = ['#a6093d','#1b2a4a','#387c9c','#a56a24','#6853a0','#39764b'];
  const fmt = n => n == null ? '—' : Math.round(n).toLocaleString('ru-RU');
  const day = t => new Intl.DateTimeFormat('sv-SE', {timeZone:'Europe/Moscow',
    year:'numeric', month:'2-digit', day:'2-digit'}).format(new Date(t));
  const stamp = t => new Intl.DateTimeFormat('ru-RU', {timeZone:'Europe/Moscow',
    day:'2-digit', month:'2-digit', year:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit'}).format(new Date(t));
  const get = async path => {
    const r = await fetch('data/lot_history/series/'+path+'.json', {cache:'no-cache'});
    if (!r.ok) throw Error('HTTP '+r.status);
    return r.json();
  };
  let runs = [], projects = new Map();
  const reliable = r => r && ['ok','ok_empty'].includes(r.status);
  function value(rows, metric) {
    if (!rows.length || rows.some(r=>!reliable(r))) return null;
    if (metric === 'lots') return rows.reduce((s,r)=>s+r.lots,0);
    if (metric === 'area') return rows.some(r=>r.area==null) ? null : rows.reduce((s,r)=>s+r.area,0);
    const area = rows.reduce((s,r)=>s+(r.priced_area||0),0);
    return area ? rows.reduce((s,r)=>s+(r.price_area_sum||0),0)/area : null;
  }
  function options(select, entries, previous) {
    select.replaceChildren(...entries.map(([id,name])=>new Option(name,id)));
    if (entries.some(([id])=>id===previous)) select.value=previous;
  }
  function corpora() {
    const p=projects.get(el('runProject').value), sel=el('runCorpus');
    options(sel, [['','Весь проект'], ...[...(p?.targets||new Map())].map(([id,name])=>[id,name])], sel.value);
  }
  function svgNode(tag, attrs, text) {
    const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
    if (text!=null) n.textContent=text;
    return n;
  }
  function draw() {
    const p=projects.get(el('runProject').value), corpus=el('runCorpus').value;
    const metric=el('runMetric').value, from=el('runFrom').value, to=el('runTo').value;
    const selected=runs.filter(r=>(!from||day(r.started)>=from)&&(!to||day(r.started)<=to));
    const graph=el('runGraph'), table=el('runTable'); graph.replaceChildren(); table.replaceChildren();
    if (!p || !selected.length) { el('runStatus').textContent='Нет замеров в выбранном диапазоне.'; return; }
    const targets=[...p.targets.keys()];
    const series=corpus ? [[corpus,p.targets.get(corpus)]] : [['',p.name+' · весь проект']];
    if (!corpus && el('runOverlay').checked && targets.length>1)
      series.push(...[...p.targets]);
    const points=selected.map(run=>{
      const byId=new Map(run.targets.map(r=>[r.target,r]));
      return series.map(([id])=>value((id?[id]:targets).map(t=>byId.get(t)||null),metric));
    });
    const values=points.flat().filter(v=>v!=null && Number.isFinite(v));
    el('runStatus').textContent=selected.length+' прогонов. Пробел означает отсутствие подтверждённого замера. Итог проекта показан при покрытии всех известных корпусов.';
    el('runOverlay').disabled=!!corpus;
    if (values.length) {
      const w=840,h=280,l=90,r=18,top=14,bottom=48;
      const times=selected.map(v=>Date.parse(v.started)), start=times[0], end=times[times.length-1];
      let lo=Math.min(...values), hi=Math.max(...values);
      if (lo===hi) {const pad=Math.max(1,hi*.05); lo=Math.max(0,lo-pad); hi+=pad;}
      const x=i=>l+(end===start?.5:(times[i]-start)/(end-start))*(w-l-r);
      const y=v=>top+(hi-v)/(hi-lo)*(h-top-bottom);
      const svg=svgNode('svg',{viewBox:'0 0 '+w+' '+h,role:'img','aria-label':'Динамика по прогонам',style:'width:100%;height:auto'});
      for(let i=0;i<=4;i++) {
        const v=lo+(hi-lo)*i/4, yy=y(v);
        svg.append(svgNode('line',{x1:l,x2:w-r,y1:yy,y2:yy,stroke:'#e3e5ea'}),
          svgNode('text',{x:l-8,y:yy+4,'text-anchor':'end',fill:'#666','font-size':11},fmt(v)));
      }
      const ticks=new Set(Array.from({length:Math.min(5,selected.length)},(_,i)=>
        Math.round(i*(selected.length-1)/Math.max(1,Math.min(5,selected.length)-1))));
      for (const i of ticks) svg.append(svgNode('text',{x:x(i),y:h-24,'text-anchor':'middle',fill:'#666','font-size':10},day(selected[i].started)),
        svgNode('text',{x:x(i),y:h-10,'text-anchor':'middle',fill:'#666','font-size':10},
          new Date(times[i]).toLocaleTimeString('ru-RU',{timeZone:'Europe/Moscow',hour:'2-digit',minute:'2-digit'})));
      series.forEach((s,j)=>{
        const color=colors[j%colors.length]; let path='', connected=false;
        points.forEach((vs,i)=>{
          const v=vs[j]; if(v==null) {connected=false;return;}
          path+=(connected?' L':' M')+x(i)+' '+y(v); connected=true;
        });
        svg.append(svgNode('path',{d:path,fill:'none',stroke:color,'stroke-width':2}));
        points.forEach((vs,i)=>{
          if(vs[j]==null) return;
          const dot=svgNode('circle',{cx:x(i),cy:y(vs[j]),r:4,fill:color});
          dot.append(svgNode('title',{},s[1]+' · '+stamp(selected[i].started)+' · '+fmt(vs[j])));
          svg.append(dot);
        });
      });
      graph.append(svg);
      const legend=document.createElement('div'); legend.style.cssText='display:flex;flex-wrap:wrap;gap:12px';
      series.forEach((s,j)=>{const label=document.createElement('span'); label.style.color=colors[j%colors.length]; label.textContent='● '+s[1]; legend.append(label);});
      graph.append(legend);
    } else graph.textContent='Подтверждённых значений для выбранного показателя нет.';
    const header=table.insertRow();
    for(const text of ['Время МСК',...series.map(s=>s[1])]) {
      const th=document.createElement('th'); th.textContent=text; th.style.padding='6px'; header.append(th);
    }
    selected.forEach((run,i)=>{
      const row=table.insertRow();
      for(const text of [stamp(run.started),...points[i].map(fmt)]) {
        const cell=row.insertCell(); cell.textContent=text; cell.style.cssText='padding:6px;border-top:1px solid #e3e5ea';
      }
    });
  }
  async function init() {
    try {
      const index=await get('index');
      runs=(await Promise.all(index.months.map(get))).flat().sort((a,b)=>a.started.localeCompare(b.started));
      for(const run of runs) for(const row of run.targets) {
        if(!projects.has(row.project_id)) projects.set(row.project_id,{name:row.project,targets:new Map()});
        const p=projects.get(row.project_id); p.name=row.project||p.name;
        p.targets.set(row.target,row.corpus||row.target);
      }
      options(el('runProject'),[...projects].map(([id,p])=>[id,p.name]).sort((a,b)=>a[1].localeCompare(b[1],'ru')));
      corpora();
      if(runs.length) {el('runFrom').value=day(runs[0].started); el('runTo').value=day(runs[runs.length-1].started);}
      el('runProject').addEventListener('change',()=>{corpora();draw();});
      for(const id of ['runCorpus','runMetric','runFrom','runTo','runOverlay']) el(id).addEventListener('change',draw);
      draw();
    } catch(e) {el('runStatus').textContent='Не удалось загрузить историю прогонов. Обновите страницу.'; console.error(e);}
  }
  init();
})();
