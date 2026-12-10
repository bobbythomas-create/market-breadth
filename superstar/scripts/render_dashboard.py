#!/usr/bin/env python3
"""Render the superstar dashboard (v4): tabbed SPA with charts, plain-English
observations, sector breakdowns, an intuitive screener and inline guidance.

Usage: python render_dashboard.py snapshot.json [-p patterns.json] [-c changes.json] -o dashboard.html
"""
import argparse, json, sys

TEMPLATE = r'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Superstar Investor Tracker</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}
body{margin:0;font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#0a1020;color:#e6edf7;line-height:1.55}
.wrap{max-width:1280px;margin:0 auto;padding:18px 16px 70px}
h1{font-size:23px;margin:0 0 2px}h2{font-size:18px;margin:24px 0 8px}h3{font-size:15px;margin:0 0 8px}
.muted{color:#93a4bd;font-size:12.5px}.sm{font-size:12.5px}
a.lnk{color:#8ab4f8;text-decoration:none;cursor:pointer}a.lnk:hover{text-decoration:underline}
nav{display:flex;gap:6px;flex-wrap:wrap;margin:14px 0 0}
nav button{background:#131d33;border:1px solid #2b3a55;color:#e6edf7;border-radius:8px;padding:8px 15px;cursor:pointer;font-size:14px}
nav button.active{background:#2563eb;border-color:#2563eb;font-weight:600}
.help{background:#0f1a2e;border-left:3px solid #2563eb;border-radius:0 8px 8px 0;padding:9px 13px;margin:14px 0;font-size:12.5px;color:#b9c8de}
.help b{color:#e6edf7}
.warn{background:#2a1f0a;border-left:3px solid #f59e0b;border-radius:0 8px 8px 0;padding:9px 13px;margin:12px 0;font-size:12.5px;color:#e8d5a8}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:10px;margin:12px 0}
.kpi{background:#131d33;border:1px solid #22304a;border-radius:10px;padding:12px 13px}
.kpi.clk{cursor:pointer}.kpi.clk:hover{border-color:#2563eb}
.kpi-v{font-size:17px;font-weight:650;margin-bottom:1px}
.card{background:#131d33;border:1px solid #22304a;border-radius:11px;padding:15px;margin:11px 0}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:12px}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;color:#93a4bd;font-weight:500;padding:7px 6px;border-bottom:1px solid #22304a;white-space:nowrap;font-size:12px}
td{padding:7px 6px;border-bottom:1px solid #1a2437;vertical-align:middle}
td.num,th.num{text-align:right;white-space:nowrap}
tr.hi:hover{background:#182645}
.light{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:middle}
.chip{display:inline-block;border:1px solid #3b4d6b;border-radius:999px;padding:3px 11px;font-size:12px;margin:2px;cursor:pointer;background:#0f1a2e;color:#e6edf7}
.chip:hover{border-color:#8ab4f8}
.up{color:#34d399}.dn{color:#f87171}.fl{color:#fbbf24}
.hm{display:inline-flex;gap:2px}.hm i{width:14px;height:15px;border-radius:3px;display:inline-block}
.controls{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0;align-items:center}
input,select{background:#0f1a2e;border:1px solid #2b3a55;color:#e6edf7;border-radius:8px;padding:7px 10px;font-size:13px}
label{font-size:12px;color:#93a4bd;display:inline-flex;gap:5px;align-items:center}
.badge{font-size:11px;padding:3px 9px;border-radius:999px;font-weight:600;white-space:nowrap}
.b-HIGH{background:#0d3b26;color:#34d399}.b-WATCH{background:#3d2f08;color:#fbbf24}.b-LOW{background:#1c2740;color:#93a4bd}
.tag{font-size:11px;background:#1c2740;padding:3px 9px;border-radius:999px;margin-left:6px;color:#b9c8de}
.bar{display:flex;height:9px;border-radius:5px;overflow:hidden;background:#0f1a2e;margin:4px 0}
.bar i{height:100%}
.obs{background:#0f1a2e;border:1px dashed #2b3a55;border-radius:9px;padding:11px 13px;margin:11px 0;font-size:13px}
.obs b{color:#8ab4f8}.obs div{margin:6px 0}
.back{display:inline-block;margin:6px 0 10px}
footer{margin-top:36px;border-top:1px solid #22304a;padding-top:13px;font-size:11.5px;color:#7d8ca5;line-height:1.75}
.legend{display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;color:#93a4bd;margin:6px 0}
.legend span{display:inline-flex;align-items:center;gap:5px}
ol.rt{margin:0;padding-left:18px;line-height:1.95;font-size:13px}
</style></head><body><div class="wrap">
<h1>Superstar Investor Tracker</h1>
<p class="muted" id="meta"></p>
<nav id="nav"></nav>
<div id="view"></div>
<footer><b>How to read this, and what it cannot tell you.</b><br>
1) Source is quarterly shareholding filed with the exchanges. Only stakes of 1% or more are disclosed, so a position shown as exited may simply have fallen below 1%, and buying under 1% is invisible.<br>
2) Filings lag the market. The reference quarter is the latest complete one; investors may have traded since.<br>
3) Conviction scores rank observed behaviour only. They carry no view on valuation, business quality or timing.<br>
4) Free public sources; figures can differ slightly between aggregators. A research aid, not investment advice.</footer>
</div>
<script>
var SNAP=__SNAP__,PAT=__PAT__,CHG=__CHG__;
var Q=SNAP.meta.quarters||[],FQ=SNAP.meta.filing_quarter||(Q.length?Q[Q.length-1]:"latest");
var G="#34d399",R="#f87171",A="#fbbf24",NEU="#475b7d";
var SECCOL=["#60a5fa","#34d399","#fbbf24","#f87171","#a78bfa","#22d3ee","#fb923c","#f472b6","#84cc16","#94a3b8"];
var ANCHOR=0; // 0 = latest complete quarter, 1 = one quarter back, 2 = two back
function aIdx(){return Math.max(0,Q.length-1-ANCHOR);}
function aQ(){return Q[aIdx()]||FQ;}
function atA(hist){ // recompute stake/status at the chosen anchor quarter
  var qi=aIdx();
  var cur=(hist&&hist.length>qi)?hist[qi]:null; if(cur===undefined)cur=null;
  var prev=(qi>0&&hist&&hist.length>qi-1)?hist[qi-1]:null; if(prev===undefined)prev=null;
  var sig;
  if(cur!=null&&(prev==null||prev===0))sig="new";
  else if(cur==null&&prev!=null)sig="exited";
  else if(cur!=null&&prev!=null){sig=(cur-prev>1e-9)?"added":(prev-cur>1e-9)?"trimmed":"hold";}
  else sig="hold";
  var qoq=(cur!=null&&prev!=null)?+(cur-prev).toFixed(2):null;
  return {cur:cur,prev:prev,sig:sig,qoq:qoq,qi:qi};
}
function anchorBar(){
  if(Q.length<2)return "";
  var opts="";
  for(var k=0;k<Math.min(3,Q.length-1);k++){
    var lbl=k===0?"Latest ("+esc(Q[Q.length-1])+")":k===1?"Latest \u22121 ("+esc(Q[Q.length-2])+")":"Latest \u22122 ("+esc(Q[Q.length-3])+")";
    opts+='<option value="'+k+'"'+(k===ANCHOR?" selected":"")+">"+lbl+"</option>";}
  return '<div class="controls" style="margin:12px 0 4px"><label style="font-size:12.5px"><b style="color:#e6edf7">Viewing quarter:</b> '+
    '<select onchange="setAnchor(this.value)">'+opts+'</select></label>'+
    '<span class="muted">Shifts every stake %, status and change on full-depth investors to that quarter. Values shown are latest-disclosed.</span></div>';}
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
function cr(v){if(v==null)return "\u2014";if(v>=100000)return "\u20b9"+(v/100000).toFixed(2)+" L Cr";return "\u20b9"+Math.round(v).toLocaleString("en-IN")+" Cr";}
function pc(p){if(p==null)return "\u2014";var c=p>0?"up":p<0?"dn":"fl",m=p>0?"\u25b2":p<0?"\u25bc":"\u2022";return '<span class="'+c+'">'+m+" "+Math.abs(p).toFixed(1)+"%</span>";}
function dot(c){return '<span class="light" style="background:'+c+';box-shadow:0 0 5px '+c+'"></span>';}
var sigC={"new":G,added:G,hold:NEU,trimmed:R,exited:R};
var sigLabel={"new":"New position",added:"Added",hold:"Unchanged",trimmed:"Trimmed",exited:"Exited or below 1%"};
var invById={};SNAP.investors.forEach(function(i){invById[i.id]=i;});
function iL(id){return '<a class="lnk" href="#inv/'+id+'">'+esc(invById[id]?invById[id].name:id)+'</a>';}
function sL(tk,nm){return '<a class="lnk" href="#stk/'+encodeURIComponent(tk)+'">'+esc(nm||tk)+'</a>';}
function cL(s){return '<a class="lnk" href="#sec/'+encodeURIComponent(s)+'">'+esc(s)+'</a>';}
function tkOf(o){return o.ticker||String(o.stock||"").toUpperCase().replace(/ /g,"-");}

var STK={},SEC={};
SNAP.investors.forEach(function(inv){
  var pv=inv.portfolio_value_cr||0,full=inv.holdings&&inv.holdings.length;
  var src=full?inv.holdings:(inv.top_holdings||[]);
  var buyN={},sellN={};
  (inv.recent_buys||[]).forEach(function(b){buyN[b.stock]=1;});
  (inv.recent_sells||[]).forEach(function(b){sellN[b.stock]=1;});
  src.forEach(function(h){var tk=tkOf(h);
    if(!STK[tk])STK[tk]={ticker:tk,name:h.stock,sector:null,owners:[],fund:((SNAP.stocks||{})[tk]||{}).fundamentals||null};
    if(h.sector)STK[tk].sector=h.sector;
    if(!STK[tk].owners.some(function(o){return o.id===inv.id;}))
      STK[tk].owners.push({id:inv.id,type:inv.type,holding_pct:h.holding_pct==null?null:h.holding_pct,
        qoq:h.qoq_change_pct==null?null:h.qoq_change_pct,
        weight:(pv&&h.value_cr)?+(100*h.value_cr/pv).toFixed(2):null,value_cr:h.value_cr==null?null:h.value_cr,
        signal:h.signal||(buyN[h.stock]?"added":sellN[h.stock]?"trimmed":"hold"),
        history:h.history||[],summaryOnly:!full});});
  if(!full)(inv.recent_buys||[]).forEach(function(b){var tk=tkOf(b);
    if(!STK[tk])STK[tk]={ticker:tk,name:b.stock,sector:null,owners:[],fund:null};
    if(!STK[tk].owners.some(function(o){return o.id===inv.id;}))
      STK[tk].owners.push({id:inv.id,type:inv.type,holding_pct:null,qoq:b.change_pct,weight:null,
        value_cr:null,signal:"added",history:[],summaryOnly:true});});
  (inv.top_sectors||[]).forEach(function(s){
    if(!SEC[s.name])SEC[s.name]={name:s.name,value:0,investors:[],stocks:{}};
    SEC[s.name].value+=pv*(s.pct||0)/100;
    SEC[s.name].investors.push({id:inv.id,name:inv.name,type:inv.type,pct:s.pct,val:pv*(s.pct||0)/100});});
});
Object.keys(STK).forEach(function(tk){var s=STK[tk];if(s.sector){if(!SEC[s.sector])SEC[s.sector]={name:s.sector,value:0,investors:[],stocks:{}};SEC[s.sector].stocks[tk]=1;}});
var convByTk={};((PAT&&PAT.conviction)||[]).forEach(function(c){convByTk[c.ticker]=c;});
var fullDepth=SNAP.investors.filter(function(i){return i.holdings&&i.holdings.length;});

function streak(h,d){var v=(h||[]).filter(function(x){return x!=null;}),n=0;
  for(var i=v.length-1;i>0;i--){if((v[i]-v[i-1])*d>1e-9)n++;else break;}return n;}
function heat(h){if(!h||!h.filter(function(x){return x!=null;}).length)return '<span class="muted">no history yet</span>';
  var o="",ai=aIdx();for(var i=0;i<h.length;i++){var v=h[i],p=i>0?h[i-1]:null,c="#16203a",t=(Q[i]||("Q"+(i+1)));
    if(v!=null){t+=": "+v+"%";if(p!=null){var d=v-p;c=d>0.001?G:d<-0.001?R:NEU;t+=" ("+(d>0?"+":"")+d.toFixed(2)+" vs prev)";}else{c=NEU;t+=" (first disclosed)";}}
    else t+=": below 1% or not disclosed";
    var ring=(i===ai&&ANCHOR>0)?";outline:2px solid #8ab4f8;outline-offset:1px":"";
    o+='<i style="background:'+c+ring+'" title="'+esc(t)+'"></i>';}
  return '<span class="hm">'+o+'</span>';}
function barChart(items,color,unit){
  if(!items.length)return '<p class="muted">Nothing to show.</p>';
  var mx=Math.max.apply(null,items.map(function(i){return Math.abs(i.val);}))||1;
  return items.map(function(i){return '<div style="margin:7px 0"><div style="display:flex;justify-content:space-between;font-size:12.5px"><span>'+
    (i.link||esc(i.label))+'</span><b class="'+(i.val<0?"dn":"up")+'">'+(i.val>0?"+":"")+i.val+(unit||"")+'</b></div>'+
    '<div class="bar"><i style="width:'+(Math.abs(i.val)/mx*100)+'%;background:'+(i.val<0?R:color)+'"></i></div></div>';}).join("");}
function lineChart(pts,w,h){
  if(!pts||pts.length<2)return "";
  var vs=pts.map(function(p){return p.v;}),mn=Math.min.apply(null,vs),mx=Math.max.apply(null,vs),rg=(mx-mn)||1;
  var X=function(i){return 36+i*(w-50)/(pts.length-1);},Y=function(v){return h-26-((v-mn)/rg)*(h-44);};
  var d=pts.map(function(p,i){return (i?"L":"M")+X(i).toFixed(1)+" "+Y(p.v).toFixed(1);}).join(" ");
  var area=d+" L "+X(pts.length-1).toFixed(1)+" "+(h-26)+" L "+X(0).toFixed(1)+" "+(h-26)+" Z";
  var dots=pts.map(function(p,i){return '<circle cx="'+X(i).toFixed(1)+'" cy="'+Y(p.v).toFixed(1)+'" r="3.2" fill="#60a5fa"><title>'+esc(p.q)+": "+cr(p.v)+'</title></circle>';}).join("");
  var lbl=pts.map(function(p,i){return (i%2===0||i===pts.length-1)?'<text x="'+X(i).toFixed(1)+'" y="'+(h-9)+'" fill="#7d8ca5" font-size="9" text-anchor="middle">'+esc(p.q)+'</text>':"";}).join("");
  return '<svg viewBox="0 0 '+w+' '+h+'" style="width:100%;height:auto"><path d="'+area+'" fill="#60a5fa" opacity="0.13"/>'+
    '<path d="'+d+'" fill="none" stroke="#60a5fa" stroke-width="2"/>'+dots+lbl+
    '<text x="3" y="15" fill="#7d8ca5" font-size="9">'+cr(mx)+'</text><text x="3" y="'+(h-30)+'" fill="#7d8ca5" font-size="9">'+cr(mn)+'</text></svg>';}
function donut(items){
  var tot=items.reduce(function(a,b){return a+b.val;},0)||1,ang=-Math.PI/2,seg="";
  items.forEach(function(it,i){var a2=ang+2*Math.PI*it.val/tot,lg=(a2-ang)>Math.PI?1:0;
    var x1=60+42*Math.cos(ang),y1=60+42*Math.sin(ang),x2=60+42*Math.cos(a2),y2=60+42*Math.sin(a2);
    seg+='<path d="M '+x1.toFixed(1)+' '+y1.toFixed(1)+' A 42 42 0 '+lg+' 1 '+x2.toFixed(1)+' '+y2.toFixed(1)+
      '" fill="none" stroke="'+SECCOL[i%10]+'" stroke-width="17"><title>'+esc(it.label)+": "+(100*it.val/tot).toFixed(1)+'%</title></path>';ang=a2;});
  var leg=items.map(function(it,i){return '<span><i style="width:9px;height:9px;border-radius:2px;background:'+SECCOL[i%10]+
    ';display:inline-block"></i>'+esc(it.label)+" "+(100*it.val/tot).toFixed(0)+"%</span>";}).join("");
  return '<div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap"><svg viewBox="0 0 120 120" style="width:120px;flex:none">'+
    seg+'</svg><div class="legend" style="flex-direction:column;gap:4px">'+leg+'</div></div>';}
function helpBox(t){return '<div class="help">'+t+'</div>';}
function legendRow(){return '<div class="legend"><span>'+dot(G)+'New or added</span><span>'+dot(NEU)+
  'Unchanged</span><span>'+dot(R)+'Trimmed or exited</span></div>';}


function topPanel(){
  // Net-worth change bar chart (top 8 by |change|)
  var inv=SNAP.investors;
  var movers=inv.filter(function(i){return i.value_change_pct!=null&&Math.abs(i.value_change_pct)>0;})
    .sort(function(a,b){return Math.abs(b.value_change_pct)-Math.abs(a.value_change_pct);}).slice(0,8);
  // Sector donut across all investors
  var secTot=Object.keys(SEC).map(function(k){return {label:k,val:SEC[k].value};})
    .filter(function(x){return x.val>0;}).sort(function(a,b){return b.val-a.val;}).slice(0,10);
  // Stocks with most owners (highest quarterly change proxy)
  var topStk=Object.keys(STK).map(function(k){return STK[k];}).sort(function(a,b){return b.owners.length-a.owners.length;}).slice(0,5);
  var h='<div class="grid2" style="margin:12px 0">';
  // Left: biggest movers
  h+='<div class="card"><h3>Biggest portfolio moves <span class="muted">QoQ value change %</span></h3>'+
    barChart(movers.map(function(i){return {label:i.name.split(" ").slice(0,2).join(" "),link:iL(i.id),val:+(i.value_change_pct).toFixed(1)};}),"#60a5fa","%")+'</div>';
  // Middle: stocks with most owners
  h+='<div class="card"><h3>Most-held stocks <span class="muted">total superstar ownership %</span></h3>'+
    barChart(topStk.map(function(s){var mx=Math.max.apply(null,[0].concat(s.owners.map(function(o){return o.holding_pct||0;})));
      return {label:s.name,link:sL(s.ticker,s.name),val:mx};}),"#34d399","%")+'</div>';
  // Right: sector donut
  h+='<div class="card"><h3>Preferred sectors <span class="muted">share of all tracked capital</span></h3>'+donut(secTot)+'</div>';
  h+='</div>';return h;
}
function changeInfographic(){
  // Aggregate the biggest changes across all full-depth investors at the anchor quarter.
  var news=[],exits=[],adds=[],trims=[];
  fullDepth.forEach(function(inv){
    (inv.holdings||[]).forEach(function(x){var a=atA(x.history);
      var rec={inv:inv,stock:x.stock,tk:tkOf(x),sec:x.sector,cur:a.cur,prev:a.prev,qoq:a.qoq};
      if(a.sig==="new")news.push(rec);
      else if(a.sig==="exited")exits.push(rec);
      else if(a.sig==="added")adds.push(rec);
      else if(a.sig==="trimmed")trims.push(rec);});
  });
  adds.sort(function(a,b){return b.qoq-a.qoq;});trims.sort(function(a,b){return a.qoq-b.qoq;});
  news.sort(function(a,b){return (b.cur||0)-(a.cur||0);});exits.sort(function(a,b){return (b.prev||0)-(a.prev||0);});
  // consensus: stocks owned by 2+ superstars
  var consensus=Object.keys(STK).map(function(k){return STK[k];}).filter(function(s){return s.owners.length>=2;})
    .sort(function(a,b){return b.owners.length-a.owners.length;});
  var tile=function(color,icon,label,count,note){return '<div style="flex:1;min-width:150px;background:#0f1a2e;border:1px solid #22304a;border-top:3px solid '+color+';border-radius:9px;padding:11px 13px">'+
    '<div style="font-size:22px;font-weight:700;color:'+color+'">'+icon+" "+count+'</div><div style="font-weight:600;font-size:13px;margin:2px 0">'+label+'</div><div class="muted" style="font-size:11.5px">'+note+'</div></div>';};
  var chipRow=function(items,color,fmt){return items.length?('<div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 2px">'+
    items.slice(0,8).map(function(r){return '<span style="background:#0f1a2e;border:1px solid '+color+';border-radius:8px;padding:4px 9px;font-size:12px">'+fmt(r)+'</span>';}).join("")+
    (items.length>8?'<span class="muted" style="font-size:11.5px;align-self:center">+'+(items.length-8)+" more</span>":"")+'</div>'):'<p class="muted" style="font-size:12px;margin:6px 0">None at this quarter.</p>';};
  var h='<div class="card" style="border-top:3px solid #2563eb">'+
    '<h2 style="margin:0 0 3px">What stands out in '+esc(aQ())+'</h2>'+
    '<p class="muted" style="margin:0 0 12px">The point of this tracker is to catch the biggest moves. This is the change map across the '+fullDepth.length+' full-depth books, recomputed for whichever quarter you select above.</p>'+
    '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:6px">'+
    tile(G,"\u25b2",news.length===1?"new position":"new positions",news.length,"fresh entries this quarter")+
    tile("#8ab4f8","\u25c9",consensus.length===1?"crowded stock":"crowded stocks",consensus.length,"owned by 2+ superstars")+
    tile("#fbbf24","\u25b3",adds.length===1?"stake increase":"stake increases",adds.length,"added to existing")+
    tile(R,"\u25bc",exits.length===1?"exit":"exits",exits.length,"dropped or below 1%")+
    '</div>';
  h+='<div style="margin-top:10px"><b class="up" style="font-size:13px">\u25b2 Biggest new entries</b>';
  h+='<p class="muted" style="margin:2px 0 0;font-size:12px">Fresh entries at a meaningful stake are the highest-information event in filing data.</p>';
  h+=chipRow(news,"#1f6b47",function(r){return sL(r.tk,r.stock)+' <b class="up">'+(r.cur!=null?r.cur+"%":"new")+'</b> <span class="muted">'+esc(r.inv.name.split(" ")[0])+'</span>';});
  h+='</div><div style="margin-top:12px"><b style="color:#fbbf24;font-size:13px">\u25b3 Biggest adds</b>';
  h+=chipRow(adds,"#5a4a1a",function(r){return sL(r.tk,r.stock)+' <b class="up">+'+r.qoq+'pp</b> <span class="muted">'+esc(r.inv.name.split(" ")[0])+'</span>';});
  h+='</div><div style="margin-top:12px"><b class="dn" style="font-size:13px">\u25bc Biggest trims and exits</b>';
  h+=chipRow(trims.concat(exits),"#6b2222",function(r){return sL(r.tk,r.stock)+' <b class="dn">'+(r.qoq!=null?r.qoq+"pp":"exit")+'</b> <span class="muted">'+esc(r.inv.name.split(" ")[0])+'</span>';});
  h+='</div><div style="margin-top:12px"><b style="color:#8ab4f8;font-size:13px">\u25c9 Where superstars agree</b>';
  h+='<p class="muted" style="margin:2px 0 0;font-size:12px">Crowding is the strongest signal this data produces on its own; agreement across individuals and FIIs is stronger still.</p>';
  h+=chipRow(consensus,"#274060",function(s){var ind=s.owners.filter(function(o){return o.type!=="fii";}).length,fi=s.owners.length-ind;
    return sL(s.ticker,s.name)+' <b style="color:#8ab4f8">'+s.owners.length+'</b> <span class="muted">'+ind+"i/"+fi+"f</span>";});
  h+='</div></div>';
  return h;
}
var V={};
V.overview=function(){
  var iv=SNAP.investors,tot=iv.reduce(function(a,i){return a+(i.portfolio_value_cr||0);},0);
  var mv=iv.filter(function(i){return i.value_change_pct!=null;});
  var up=null,dn=null;
  mv.forEach(function(i){if(!up||i.value_change_pct>up.value_change_pct)up=i;if(!dn||i.value_change_pct<dn.value_change_pct)dn=i;});
  var multi=Object.keys(STK).map(function(k){return STK[k];}).filter(function(s){return s.owners.length>=2;})
    .sort(function(a,b){return b.owners.length-a.owners.length;});
  var h=helpBox("<b>Start here.</b> This is the 60-second read: how much money is tracked, who moved most, and which stocks more than one superstar owns. Every name is a link \u2014 click any investor, stock or sector to drill in.");
  h+='<div class="warn"><b>Latest filed quarter: '+esc(FQ)+'.</b> '+esc(SNAP.meta.valuation_note||"")+'</div>';
  h+=anchorBar();
  h+='<div class="kpis">'+
   '<div class="kpi clk" onclick="go(\'investors\')"><div class="kpi-v">'+iv.length+'</div><div class="muted">superstars tracked</div></div>'+
   '<div class="kpi"><div class="kpi-v">'+cr(tot)+'</div><div class="muted">combined disclosed value</div></div>'+
   '<div class="kpi clk" onclick="go(\'stocks\')"><div class="kpi-v">'+Object.keys(STK).length+'</div><div class="muted">distinct stocks seen</div></div>'+
   '<div class="kpi clk" onclick="go(\'stocks\')"><div class="kpi-v">'+multi.length+'</div><div class="muted">owned by 2+ superstars</div></div>'+
   (up?'<div class="kpi clk" onclick="go(\'inv/'+up.id+'\')"><div class="kpi-v">'+pc(up.value_change_pct)+'</div><div class="muted">top gainer: '+esc(up.name.split(" ").slice(0,2).join(" "))+'</div></div>':"")+
   (dn?'<div class="kpi clk" onclick="go(\'inv/'+dn.id+'\')"><div class="kpi-v">'+pc(dn.value_change_pct)+'</div><div class="muted">weakest: '+esc(dn.name.split(" ").slice(0,2).join(" "))+'</div></div>':"")+
   '</div>';
  h+=topPanel();
  h+=changeInfographic();
  h+='<h2>Most widely owned stocks</h2><div class="card"><p class="muted" style="margin:0 0 8px">Ranked by how many tracked superstars hold the name. Click through to see stakes and who is adding.</p>'+
   '<table><tr><th>Stock</th><th class="num">Owners</th><th>Held by</th></tr>'+
   multi.slice(0,10).map(function(s){return '<tr class="hi"><td>'+dot(s.owners.length>=3?G:A)+sL(s.ticker,s.name)+'</td><td class="num"><b>'+
    s.owners.length+'</b></td><td class="muted">'+s.owners.map(function(o){return iL(o.id);}).join(", ")+'</td></tr>';}).join("")+'</table></div>';
  var top=iv.slice().sort(function(a,b){return (b.portfolio_value_cr||0)-(a.portfolio_value_cr||0);}).slice(0,8);
  h+='<h2>Largest portfolios</h2><div class="card">'+barChart(top.map(function(i){return {label:i.name,link:iL(i.id),val:Math.round(i.portfolio_value_cr)};}),"#60a5fa"," Cr")+'</div>';
  return h;};

V.investors=function(){
  return helpBox("<b>Who to look at.</b> <b>Depth</b> tells you what is loaded: <i>Full</i> means every stock plus quarter-by-quarter history; <i>Summary</i> means top holdings and latest trades only. Click a name for the complete picture.")+
  '<div class="controls"><input id="iq" placeholder="Search investor name\u2026" oninput="rInv()" style="min-width:210px">'+
  '<select id="itype" onchange="rInv()"><option value="all">Individuals and FIIs</option><option value="individual">Individuals only</option><option value="fii">FIIs only</option></select>'+
  '<select id="isort" onchange="rInv()"><option value="value">Sort by portfolio value</option><option value="chg">Sort by quarterly change</option><option value="stocks">Sort by number of stocks</option><option value="name">Sort by name</option></select>'+
  '</div><div id="itbl"></div><script>rInv()<\/script>';};

V.inv=function(id){
  var i=invById[id];if(!i)return "<p>Unknown investor.</p>";
  var pv=i.portfolio_value_cr||0,full=i.holdings&&i.holdings.length;
  var h='<a class="lnk back" href="#investors">\u2190 All investors</a>';
  // anchor-aware new/exited counts
  var nNew=0,nExit=0;
  if(full)i.holdings.forEach(function(x){var a=atA(x.history);if(a.sig==="new")nNew++;else if(a.sig==="exited")nExit++;});
  h+='<div class="card"><h2 style="margin:0 0 6px">'+esc(i.name)+'<span class="tag">'+(i.type==="fii"?"Foreign institution":"Individual")+'</span></h2>'+
    (i.bio?'<p class="muted" style="margin:0 0 8px">'+esc(i.bio)+'</p>':"")+
    '<div class="kpis" style="margin:8px 0 0">'+
    '<div class="kpi"><div class="kpi-v">'+cr(pv)+'</div><div class="muted">disclosed value</div></div>'+
    '<div class="kpi"><div class="kpi-v">'+pc(i.value_change_pct)+'</div><div class="muted">value change QoQ</div></div>'+
    '<div class="kpi"><div class="kpi-v">'+(i.num_stocks!=null?i.num_stocks:(i.holdings||[]).length)+'</div><div class="muted">stocks held</div></div>'+
    (full?'<div class="kpi"><div class="kpi-v">'+nNew+" / "+nExit+'</div><div class="muted">new / exited in '+esc(aQ())+'</div></div>':"")+
    '</div></div>';
  if(full)h+=anchorBar();
  if(i.networth_history&&i.networth_history.length>1)
    h+='<div class="card"><h3>Portfolio value history</h3>'+lineChart(i.networth_history.map(function(p){return {q:p.q,v:p.v};}),640,160)+
      '<p class="muted">Disclosed value by quarter. Movement combines share-price change and actual buying or selling.</p></div>';
  h+='<div class="grid2">';
  if((i.top_sectors||[]).length)h+='<div class="card"><h3>Sector mix</h3>'+donut(i.top_sectors.map(function(s){return {label:s.name,val:s.pct};}))+
    '<p class="muted">Share of portfolio by sector. Open the Sectors tab to see who else invests there.</p></div>';
  var buys,sells,movesNote;
  if(full){ // every stock with any stake change at the anchor quarter, not just the top few
    var inc=[],dec=[];
    i.holdings.forEach(function(x){var a=atA(x.history);
      if(a.qoq!=null&&a.qoq>1e-9)inc.push({label:x.stock,link:sL(tkOf(x),x.stock),val:a.qoq});
      else if(a.sig==="new")inc.push({label:x.stock+" (new)",link:sL(tkOf(x),x.stock),val:a.cur});
      else if(a.qoq!=null&&a.qoq<-1e-9)dec.push({label:x.stock,link:sL(tkOf(x),x.stock),val:a.qoq});
      else if(a.sig==="exited")dec.push({label:x.stock+" (exited)",link:sL(tkOf(x),x.stock),val:(a.prev!=null?-a.prev:-0.01)});});
    inc.sort(function(a,b){return b.val-a.val;});dec.sort(function(a,b){return a.val-b.val;});
    buys=inc;sells=dec;movesNote="Every position that changed in "+esc(aQ())+" ("+inc.length+" up, "+dec.length+" down), not just the largest.";
  } else {
    buys=(i.recent_buys||[]).map(function(b){return {label:b.stock,link:sL(tkOf(b),b.stock),val:b.change_pct};});
    sells=(i.recent_sells||[]).map(function(b){return {label:b.stock,link:sL(tkOf(b),b.stock),val:b.change_pct};});
    movesNote="Latest disclosed trades from the summary layer. Full change list needs this investor at full depth.";
  }
  if(buys.length||sells.length)h+='<div class="card"><h3>Moves in '+esc(full?aQ():FQ)+' <span class="muted">change in stake, percentage points</span></h3>'+
    '<p class="muted" style="margin:-2px 0 8px">'+movesNote+'</p>'+
    (buys.length?'<p class="sm up" style="margin:6px 0 2px">Bought or added ('+buys.length+')</p>'+barChart(buys,G,"%"):"")+
    (sells.length?'<p class="sm dn" style="margin:10px 0 2px">Sold or trimmed ('+sells.length+')</p>'+barChart(sells,R,"%"):"")+'</div>';
  h+='</div>';
  if(full){
    var hs=i.holdings.filter(function(x){return x.value_cr;}).sort(function(a,b){return b.value_cr-a.value_cr;});
    var top3=hs.slice(0,3).reduce(function(a,b){return a+b.value_cr;},0),conc=pv?(100*top3/pv).toFixed(0):null;
    var news=i.holdings.filter(function(x){return x.signal==="new";});
    var exs=i.holdings.filter(function(x){return x.signal==="exited";});
    var longH=i.holdings.filter(function(x){return (x.history||[]).filter(function(v){return v!=null;}).length>=Q.length;});
    var big=i.holdings.filter(function(x){return x.holding_pct>=5;});
    var o='<div class="obs"><b>Reading this portfolio</b>';
    if(conc&&hs.length)o+="<div>\u2022 The top three positions are "+conc+"% of disclosed value"+
      (conc>50?" \u2014 a concentrated book, so those names drive most of the outcome":" \u2014 reasonably spread")+
      ". Largest is "+sL(tkOf(hs[0]),hs[0].stock)+" at "+cr(hs[0].value_cr)+".</div>";
    if(longH.length)o+="<div>\u2022 "+longH.length+" position(s) held continuously across all "+Q.length+" quarters, including "+
      longH.slice(0,3).map(function(x){return sL(tkOf(x),x.stock);}).join(", ")+". Undisturbed long holdings signal conviction more reliably than one quarter of buying.</div>";
    if(news.length)o+="<div>\u2022 New this quarter: "+news.map(function(x){return sL(tkOf(x),x.stock)+" ("+x.holding_pct+"%)";}).join(", ")+
      ". Fresh entries at meaningful stakes are the highest-information event in filing data.</div>";
    if(exs.length)o+="<div>\u2022 No longer disclosed: "+exs.map(function(x){return sL(tkOf(x),x.stock);}).join(", ")+
      ". Read as exits cautiously \u2014 the stake may just have slipped below the 1% disclosure floor.</div>";
    if(big.length)o+="<div>\u2022 Owns 5% or more of the company in "+big.map(function(x){return sL(tkOf(x),x.stock)+" ("+x.holding_pct+"%)";}).join(", ")+
      ". Large stakes in small companies cannot be exited quickly, which usually implies a long horizon.</div>";
    o+="</div>";h+=o;
    h+='<h2>All holdings <span class="muted">'+i.holdings.length+" disclosed positions, "+Q.length+" quarters of history</span></h2>";
    h+=helpBox("<b>History strip</b> runs oldest to newest ("+esc(Q[0])+" \u2192 "+esc(Q[Q.length-1])+"). Green = stake rose that quarter, red = fell, grey = unchanged or first disclosure, dark = below the 1% disclosure floor. Hover any square for exact figures. <b>Stake %</b> is how much of the company they own; <b>Weight %</b> is how much of their portfolio it represents.");
    h+=legendRow();
    h+='<div class="card" style="overflow-x:auto"><table><tr><th>Stock</th><th>Status</th><th class="num">Value</th><th class="num">Stake %</th><th class="num">Weight %</th><th class="num">QoQ</th><th>Trend</th><th>'+esc(Q[0])+" \u2192 "+esc(Q[Q.length-1])+'</th></tr>'+
     i.holdings.slice().map(function(x){var a=atA(x.history);return {x:x,a:a};})
      .sort(function(p,q){return (q.a.cur||0)-(p.a.cur||0)||(q.x.value_cr||0)-(p.x.value_cr||0);})
      .map(function(pair){var x=pair.x,a=pair.a,st=streak(x.history,1),sd=streak(x.history,-1);
      var val=(ANCHOR===0)?x.value_cr:null;
      return '<tr class="hi"><td>'+dot(sigC[a.sig])+sL(tkOf(x),x.stock)+
       (x.sector?'<div class="muted" style="font-size:11px">'+cL(x.sector)+'</div>':"")+'</td>'+
       '<td class="sm">'+esc(sigLabel[a.sig])+'</td>'+
       '<td class="num">'+(val!=null?cr(val):'<span class="muted" title="Value shown only for the latest quarter">\u2014</span>')+'</td>'+
       '<td class="num">'+(a.cur==null?"\u2014":a.cur)+'</td>'+
       '<td class="num">'+((val&&pv)?(100*val/pv).toFixed(1):"\u2014")+'</td>'+
       '<td class="num">'+pc(a.qoq)+'</td>'+
       '<td class="sm">'+(st>=2?'<span class="up">rising '+st+"q</span>":sd>=2?'<span class="dn">falling '+sd+"q</span>":'<span class="muted">flat</span>')+'</td>'+
       '<td>'+heat(x.history)+'</td></tr>';}).join("")+'</table></div>';
  } else {
    h+='<div class="warn"><b>Summary depth.</b> Only the largest positions and latest trades are loaded for this investor. The complete stock list and quarter history come from their own detail page, which needs a dedicated fetch \u2014 request them by name on the next run.</div>';
    h+='<div class="card"><h3>Top holdings</h3><table><tr><th>Stock</th><th class="num">Value</th><th class="num">Weight %</th></tr>'+
     (i.top_holdings||[]).map(function(t){return '<tr class="hi"><td>'+sL(tkOf(t),t.stock)+'</td><td class="num">'+cr(t.value_cr)+
      '</td><td class="num">'+(pv?(100*t.value_cr/pv).toFixed(1):"\u2014")+'</td></tr>';}).join("")+'</table></div>';
  }
  return h;};

V.stocks=function(){
  return helpBox("<b>Look up any stock</b> to see every superstar who owns it. <b>Owners</b> is the crowding count. The period selector answers: how many of them were increasing their stake over the last N quarters?")+
  '<div class="controls"><input id="sq" placeholder="Search stock name or ticker\u2026" oninput="rStk()" style="min-width:250px">'+
  '<label>Increasing over last <select id="sper" onchange="rStk()"><option>1</option><option>2</option><option selected>4</option><option>8</option></select> quarter(s)</label>'+
  '<label><input type="checkbox" id="sonly" onchange="rStk()"> only multi-owner stocks</label></div><div id="stbl"></div><script>rStk()<\/script>';};

V.stk=function(tk){
  tk=decodeURIComponent(tk);var s=STK[tk];if(!s)return "<p>Unknown stock.</p>";
  var cv=convByTk[tk],ind=s.owners.filter(function(o){return o.type!=="fii";}),fii=s.owners.filter(function(o){return o.type==="fii";});
  var mx=Math.max.apply(null,[0].concat(s.owners.map(function(o){return o.holding_pct||0;})));
  var h='<a class="lnk back" href="#stocks">\u2190 All stocks</a>';
  h+='<div class="card"><h2 style="margin:0 0 4px">'+esc(s.name)+(s.sector?'<span class="tag">'+cL(s.sector)+'</span>':"")+
   (cv?' <span class="badge b-'+cv.band+'">Conviction '+cv.score+'</span>':"")+'</h2><div class="kpis" style="margin:8px 0 0">'+
   '<div class="kpi"><div class="kpi-v">'+s.owners.length+'</div><div class="muted">superstar owners</div></div>'+
   '<div class="kpi"><div class="kpi-v">'+ind.length+" / "+fii.length+'</div><div class="muted">individuals / FIIs</div></div>'+
   '<div class="kpi"><div class="kpi-v">'+(mx||"\u2014")+'%</div><div class="muted">largest single stake</div></div>'+
   '<div class="kpi"><div class="kpi-v" id="consv">\u2014</div><div class="muted" id="consl">increasing / reducing</div></div></div></div>';
  if(ind.length&&fii.length)h+='<div class="obs"><b>Individuals and institutions agree here.</b> Held by '+ind.length+
   " individual superstar(s) and "+fii.length+" foreign institution(s). Two independent investor types reaching the same conclusion is a firmer signal than crowding inside one group.</div>";
  h+=anchorBar();
  h+='<div class="controls"><label>Measure stake change over last <select id="cper" onchange="cons(\''+esc(tk)+
   '\')"><option>1</option><option>2</option><option selected>4</option><option>8</option></select> quarter(s)</label></div>'+legendRow();
  h+='<div class="card" style="overflow-x:auto"><table><tr><th>Investor</th><th>Type</th><th>Status in '+esc(aQ())+'</th><th class="num">Stake %</th><th class="num">Weight in their book</th><th class="num">QoQ</th><th>History</th></tr>'+
   s.owners.slice().map(function(o){var a=o.history&&o.history.length?atA(o.history):{cur:o.holding_pct,sig:o.signal,qoq:o.qoq};return {o:o,a:a};})
    .sort(function(p,q){return (q.a.cur||0)-(p.a.cur||0);}).map(function(pair){var o=pair.o,a=pair.a;
    return '<tr class="hi"><td>'+dot(sigC[a.sig])+iL(o.id)+(o.summaryOnly?' <span class="muted sm">(summary)</span>':"")+'</td>'+
    '<td class="sm">'+(o.type==="fii"?"FII":"Individual")+'</td><td class="sm">'+esc(sigLabel[a.sig]||"")+'</td>'+
    '<td class="num">'+(a.cur==null?"\u2014":a.cur)+'</td><td class="num">'+(o.weight==null?"\u2014":o.weight)+'</td>'+
    '<td class="num">'+pc(a.qoq)+'</td><td>'+heat(o.history)+'</td></tr>';}).join("")+
   '</table></div><script>cons("'+esc(tk)+'")<\/script>';
  return h;};

V.sectors=function(){
  var rows=Object.keys(SEC).map(function(k){return SEC[k];}).filter(function(s){return s.value>0||Object.keys(s.stocks).length;})
    .sort(function(a,b){return b.value-a.value;});
  var tot=rows.reduce(function(a,b){return a+b.value;},0)||1;
  var h=helpBox("<b>Where the money sits.</b> Sector value is each investor's stated sector allocation applied to their portfolio value, so every tracked investor is covered. <b>Investors</b> counts how many have exposure; <b>named stocks</b> counts holdings mapped to that sector so far. Click any sector for both breakdowns.");
  h+='<div class="card"><h3>Sector split of all tracked capital</h3>'+donut(rows.slice(0,9).map(function(s){return {label:s.name,val:s.value};}))+'</div>';
  h+='<div class="card" style="overflow-x:auto"><table><tr><th>Sector</th><th class="num">Tracked value</th><th class="num">Share</th><th class="num">Investors</th><th class="num">Named stocks</th><th>Largest allocator</th></tr>'+
   rows.map(function(s){var top=s.investors.slice().sort(function(a,b){return b.val-a.val;})[0];
    return '<tr class="hi"><td>'+cL(s.name)+'</td><td class="num">'+cr(s.value)+'</td><td class="num">'+(100*s.value/tot).toFixed(1)+
    '%</td><td class="num">'+s.investors.length+'</td><td class="num">'+Object.keys(s.stocks).length+'</td>'+
    '<td class="muted sm">'+(top?esc(top.name):"\u2014")+'</td></tr>';}).join("")+'</table></div>';
  return h;};

V.sec=function(name){
  name=decodeURIComponent(name);var s=SEC[name];if(!s)return "<p>Unknown sector.</p>";
  var invs=s.investors.slice().sort(function(a,b){return b.val-a.val;}),stks=Object.keys(s.stocks);
  var h='<a class="lnk back" href="#sectors">\u2190 All sectors</a><h2>'+esc(name)+'</h2>';
  h+='<div class="kpis"><div class="kpi"><div class="kpi-v">'+cr(s.value)+'</div><div class="muted">tracked capital here</div></div>'+
   '<div class="kpi"><div class="kpi-v">'+invs.length+'</div><div class="muted">investors with exposure</div></div>'+
   '<div class="kpi"><div class="kpi-v">'+stks.length+'</div><div class="muted">named stocks</div></div></div>';
  h+='<div class="grid2"><div class="card"><h3>Investors in this sector</h3><p class="muted" style="margin:0 0 6px">Ranked by capital allocated. The last column is the share of that investor\u2019s own book.</p>'+
   '<table><tr><th>Investor</th><th>Type</th><th class="num">Allocation</th><th class="num">Of their book</th></tr>'+
   invs.map(function(v){return '<tr class="hi"><td>'+iL(v.id)+'</td><td class="sm">'+(v.type==="fii"?"FII":"Ind")+'</td><td class="num">'+
    cr(v.val)+'</td><td class="num">'+v.pct+'%</td></tr>';}).join("")+'</table></div>';
  h+='<div class="card"><h3>Stocks in this sector</h3>';
  h+=stks.length?('<table><tr><th>Stock</th><th class="num">Owners</th><th>Conviction</th></tr>'+
    stks.map(function(tk){return '<tr class="hi"><td>'+sL(tk,STK[tk].name)+'</td><td class="num">'+STK[tk].owners.length+'</td><td>'+
     (convByTk[tk]?'<span class="badge b-'+convByTk[tk].band+'">'+convByTk[tk].score+'</span>':'<span class="muted">\u2014</span>')+'</td></tr>';}).join("")+'</table>')
   :'<p class="muted">No stocks tagged to this sector yet. Stock-level sector labels arrive with full-depth investor fetches; the investor allocation on the left is already complete.</p>';
  h+='</div></div>';return h;};

V.patterns=function(){
  var h=helpBox("<b>Behaviour worth noticing.</b> All computed, none editorial. <b>Accumulation</b> = stake rose for consecutive quarters. <b>Cluster entry</b> = two or more superstars entered the same name in the same quarter. A pattern is a prompt to investigate, never a recommendation.");
  var blk=function(t,note,items,fmt){return '<div class="card"><h3>'+t+'</h3><p class="muted" style="margin:-2px 0 8px">'+note+'</p>'+
    ((items&&items.length)?items.map(fmt).join(""):'<p class="muted">None detected with the data currently loaded.</p>')+'</div>';};
  h+='<div class="grid2">';
  h+=blk("Accumulation streaks","Stake increased for two or more consecutive quarters \u2014 steady conviction rather than a single trade.",
    PAT&&PAT.accumulation_streaks,function(s){return '<div>'+dot(G)+iL(s.id)+" \u2192 "+sL(s.ticker,s.stock)+' <b class="up">'+s.quarters+' quarters</b></div>';});
  h+=blk("Distribution streaks","Stake fell for two or more consecutive quarters \u2014 a steady exit in progress.",
    PAT&&PAT.distribution_streaks,function(s){return '<div>'+dot(R)+iL(s.id)+" \u2192 "+sL(s.ticker,s.stock)+' <b class="dn">'+s.quarters+' quarters</b></div>';});
  h+=blk("Cluster entries","Two or more superstars entered or added the same stock in the same quarter.",
    PAT&&PAT.cluster_entries,function(s){return '<div>'+dot(G)+sL(s.ticker,s.stock)+' <span class="muted">'+esc(s.quarter)+" \u2014 "+
      s.investors.map(iL).join(", ")+'</span></div>';});
  h+=blk("Individual and FII overlap","Held by both an individual superstar and a foreign institution \u2014 agreement across investor types.",
    PAT&&PAT.cross_type_overlap,function(s){return '<div>'+dot(A)+sL(s.ticker,s.stock)+' <span class="muted">Ind: '+
      (s.individuals.map(iL).join(", ")||"\u2014")+" \u00b7 FII: "+(s.fiis.map(iL).join(", ")||"\u2014")+'</span></div>';});
  h+='</div>';
  var ov=PAT&&PAT.overlap;
  if(ov&&ov.ids&&ov.ids.length>1){
    h+='<h2>Portfolio overlap</h2><div class="card"><p class="muted" style="margin:0 0 8px">Share of holdings two investors have in common. Darker means more overlap. Requires full depth on both sides.</p><div style="overflow-x:auto"><table><tr><th></th>'+
     ov.ids.map(function(id){return '<th class="num">'+esc((invById[id]?invById[id].name:id).split(" ")[0])+'</th>';}).join("")+'</tr>'+
     ov.ids.map(function(id,r){return '<tr><td><b>'+iL(id)+'</b></td>'+ov.matrix[r].map(function(v){return v==null?"<td></td>":
      '<td class="num" style="background:rgba(52,211,153,'+(0.1+Math.min(v,60)/60*0.65)+')">'+(v||"")+'</td>';}).join("")+'</tr>';}).join("")+'</table></div></div>';
  }
  var wr=((PAT&&PAT.win_rate)||[]).filter(function(w){return w.priced_entries;});
  h+='<div class="grid2">';
  h+=blk("First-ever appearances","Stocks entering superstar portfolios for the first time since tracking began. Activates once a second snapshot exists.",
    PAT&&PAT.new_entrants,function(e){return '<div>'+dot(G)+sL(e.ticker,e.stock)+' <span class="muted">'+e.owner_count+' owner(s)</span></div>';});
  h+=blk("Promoter alignment","Promoter open-market activity coinciding with superstar buying. Requires SAST data.",
    PAT&&PAT.promoter_alignment,function(p){return '<div>'+dot(p.double_confirmation?G:R)+'<b>'+(p.double_confirmation?"Both buying":"Promoter selling")+
      ':</b> '+sL(p.ticker,p.stock)+'</div>';});
  h+='</div>';
  if(wr.length)h+='<h2>Entry win rate</h2><div class="card"><p class="muted" style="margin:0 0 8px">How disclosed entries performed two and four quarters later. Filing-visible entries only, so real entry prices are often better than shown.</p>'+
   '<table><tr><th>Investor</th><th class="num">Entries</th><th class="num">Avg +2Q</th><th class="num">Avg +4Q</th><th class="num">Hit rate 4Q</th></tr>'+
   wr.map(function(w){return '<tr class="hi"><td>'+iL(w.investor)+'</td><td class="num">'+w.priced_entries+'</td><td class="num">'+
    pc(w.avg_ret_2q)+'</td><td class="num">'+pc(w.avg_ret_4q)+'</td><td class="num">'+(w.win_rate_4q==null?"\u2014":w.win_rate_4q)+'%</td></tr>';}).join("")+'</table></div>';
  return h;};

V.screener=function(){
  return helpBox("<b>Find candidates, then do your own work.</b> The score rewards what filings can prove: how many superstars own it, how large a bet it is for them, whether they kept adding, how big a stake they hold, how long they have held, and whether individuals and institutions agree. It says nothing about price or business quality. Start with a preset, then loosen the filters.")+
  '<div class="controls"><b class="sm" style="color:#93a4bd">Presets:</b>'+
   '<button class="chip" onclick="preset(\'crowd\')">Widely owned (3+ superstars)</button>'+
   '<button class="chip" onclick="preset(\'convict\')">Big bets (5%+ of a portfolio)</button>'+
   '<button class="chip" onclick="preset(\'fresh\')">Sustained accumulation</button>'+
   '<button class="chip" onclick="preset(\'agree\')">Individual + FII agreement</button>'+
   '<button class="chip" onclick="preset(\'all\')">Reset</button></div>'+
  '<div class="controls">'+
   '<label title="Composite 0-100 behavioural score">Min score <input type="number" id="f_sc" value="0" style="width:62px" oninput="rScr()"></label>'+
   '<label title="How many superstars hold it">Min owners <input type="number" id="f_ow" value="1" style="width:56px" oninput="rScr()"></label>'+
   '<label title="Largest share of any single portfolio">Min weight % <input type="number" id="f_wt" value="0" style="width:56px" oninput="rScr()"></label>'+
   '<label title="Consecutive quarters of stake increase">Min streak <input type="number" id="f_st" value="0" style="width:56px" oninput="rScr()"></label>'+
   '<label><input type="checkbox" id="f_xt" onchange="rScr()"> individual + FII only</label></div>'+
  '<div id="scrtbl"></div><script>rScr()<\/script>';};

V.guide=function(){
  return '<h2>How to use this dashboard</h2>'+
  '<div class="card"><h3>The five-minute route</h3><ol class="rt">'+
  '<li><b>Overview</b> \u2014 read the "what stands out" box and the widely-owned table. That is the headline.</li>'+
  '<li><b>Screener</b> \u2014 click the "Widely owned" preset to see the crowded names.</li>'+
  '<li><b>Stock page</b> \u2014 open a candidate to see exactly who owns it, at what stake, and who is adding.</li>'+
  '<li><b>Investor page</b> \u2014 check whether the buyer\u2019s style matches yours and how large the position is for them.</li>'+
  '<li>Then leave this tool and study the business and the price. Nothing here speaks to valuation.</li></ol></div>'+
  '<div class="card"><h3>What the words mean</h3><table><tr><th>Term</th><th>Definition</th></tr>'+
  '<tr><td><b>Stake %</b></td><td>Share of the <i>company</i> owned. Above 1% must be disclosed; above 5% triggers extra filings.</td></tr>'+
  '<tr><td><b>Weight %</b></td><td>Share of the <i>investor\u2019s</i> disclosed portfolio held in that stock. High weight signals personal conviction.</td></tr>'+
  '<tr><td><b>Owners</b></td><td>Number of tracked superstars holding it \u2014 the crowding signal.</td></tr>'+
  '<tr><td><b>Accumulation streak</b></td><td>Consecutive quarters of rising stake. Separates patient buying from one-off trades.</td></tr>'+
  '<tr><td><b>Conviction score</b></td><td>0\u2013100 composite: crowding 25, position weight 20, streak 20, stake size 15, holding duration 10, individual+FII agreement 10, minus penalties for recent trimming or exit. Behavioural only.</td></tr>'+
  '<tr><td><b>New / Exited</b></td><td>First disclosure / no longer disclosed. An exit may only mean the stake fell under 1%.</td></tr>'+
  '<tr><td><b>Summary vs Full depth</b></td><td>Summary = top holdings and latest trades from the index page. Full = every position with quarter-by-quarter history from that investor\u2019s detail page.</td></tr></table></div>'+
  '<div class="card"><h3>Why the reference quarter is not the newest one</h3><p class="sm" style="margin:0">Companies file shareholding data on their own schedules, so the most recent quarter is always partly reported and would understate holdings. This dashboard anchors on <b>'+esc(FQ)+
  '</b>, the latest quarter with complete filings, while portfolio values reflect current market prices. That is also why a portfolio value can jump with no buying at all: the price moved, the holding did not.</p></div>'+
  '<div class="card"><h3>Keeping history alive \u2014 exact steps</h3><ol class="rt">'+
  '<li><b>After this run:</b> download the file named <code>superstar_snapshot_YYYY-MM-DD.json</code> that came with this dashboard. Keep it somewhere stable \u2014 a dedicated folder, Google Drive, or Dropbox. One file per run; do not overwrite older ones, so you build a dated series.</li>'+
  '<li><b>Next run:</b> start the chat, type <code>/superstar-tracker</code>, and <b>attach the most recent snapshot JSON</b> using the paperclip / upload button before sending. The skill looks in your uploads for <code>superstar_snapshot_*.json</code> and picks the newest automatically.</li>'+
  '<li><b>What you get by doing this:</b> a real quarter-on-quarter <i>diff</i> (new positions, exits, adds, trims per investor), the <i>first-ever appearance</i> radar (needs the prior universe of tickers), and <i>consensus change</i> (who moved together since last time). Without the file, each run can only show a static snapshot.</li>'+
  '<li><b>Cadence:</b> filings update once a quarter, so a run every 3 months is enough for the diff. You can run more often to refresh prices and news, but the shareholding diff only changes quarterly.</li>'+
  '<li><b>If you skip a quarter:</b> no harm \u2014 the diff simply compares against whatever snapshot you last saved and notes the gap. Supplying two files far apart still works.</li></ol>'+
  '<p class="sm muted" style="margin:8px 0 0">In Claude Code (the local version) this is automatic: snapshots are written to a folder and git-committed each run, so history accrues with no manual upload.</p></div>'+
  '<div class="card"><h3>Why not fetch full depth for all investors every run?</h3>'+
  '<p class="sm" style="margin:0 0 6px">It is a limit of <i>this chat interface</i>, not of the data or the skill. Every investor\u2019s full stock list lives on a separate detail page, and in chat each one costs:</p>'+
  '<ul class="sm" style="margin:0;padding-left:18px;line-height:1.85">'+
  '<li><b>Two tool calls each</b> \u2014 a search to surface the page, then a fetch (the fetch tool refuses URLs it has not seen in a prior result). For 60+ superstars that is 120+ calls per run.</li>'+
  '<li><b>Context budget</b> \u2014 each detail page is large (Kedia\u2019s alone was thousands of tokens). Loading all 60 at once overflows the working memory of a single chat.</li>'+
  '<li><b>Rate and time</b> \u2014 sequential fetches are slow and hit per-session limits well before all investors are covered.</li></ul>'+
  '<p class="sm" style="margin:6px 0 0"><b>The fixes, in order of practicality:</b> (1) <b>Change-driven depth</b> \u2014 on run 2+, compare each investor\u2019s index-page summary to the last snapshot and only deep-fetch the ones whose value or trades actually moved; unchanged investors keep their stored full history for free. (2) <b>Priority list</b> \u2014 name the 10\u201315 investors you care about and only those go full-depth. (3) <b>Run it in Claude Code</b>, where a script fetches all 60+ in minutes with real HTTP and no per-message budget \u2014 that is the right home for \u201cfull depth, everyone, every quarter.\u201d</p></div>'+
  '<div class="card"><h3>Turning on fundamentals, prices and the Screener gates</h3>'+
  '<p class="sm" style="margin:0 0 6px">The conviction quality gates (ROCE, D/E, promoter pledge) and the win-rate view are dark only because that data is not yet fetched \u2014 the plumbing is built and waiting. Three ways to feed it, given you have a Screener paid plan:</p>'+
  '<ul class="sm" style="margin:0;padding-left:18px;line-height:1.85">'+
  '<li><b>Public Screener pages (free, works now):</b> company pages at <code>screener.in/company/&lt;TICKER&gt;/</code> expose ROCE, ROE, debt/equity, promoter holding, pledge and 3-year growth without login. The skill can fetch these for the screening shortlist (10\u201320 stocks) each run. This needs no account at all.</li>'+
  '<li><b>Your paid export (best for bulk):</b> your plan allows Excel / screen exports. Run a Screener query for the stocks you track, export the sheet, and <b>upload it</b> alongside the snapshot. The skill reads the columns and fills fundamentals for <i>every</i> stock at once \u2014 far more than public-page fetching can cover in a session.</li>'+
  '<li><b>Live login is not possible here:</b> Claude in this chat cannot sign into your Screener account \u2014 there is no Screener connector, and your session cookie cannot be shared with the fetch tool. If you want fully automated authenticated pulls, do it in Claude Code with your own logged-in session or Screener\u2019s API, and point the skill at the output.</li></ul>'+
  '<p class="sm" style="margin:6px 0 0"><b>Prices for win-rate</b> come free from NSE bhavcopy (quarter-end closes) for the entry stocks; <b>SAST / promoter deals</b> from Trendlyne\u2019s insider-trading page. Both are on the fetch list once you turn on the deeper run.</p></div>'+
  '<div class="card"><h3>Known gaps in this build</h3><ul class="sm" style="margin:0;padding-left:18px;line-height:1.9">'+
  ((SNAP.meta.gaps||[]).map(function(g){return "<li>"+esc(g)+"</li>";}).join("")||"<li>None recorded.</li>")+'</ul></div>';};

window.go=function(h){location.hash="#"+h;};
window.setAnchor=function(v){ANCHOR=+v;route();};
window.rInv=function(){
  var q=(document.getElementById("iq")||{}).value||"",t=(document.getElementById("itype")||{}).value||"all",
      so=(document.getElementById("isort")||{}).value||"value";q=q.toLowerCase();
  var L=SNAP.investors.filter(function(i){return (t==="all"||i.type===t)&&i.name.toLowerCase().indexOf(q)>=0;});
  L.sort(function(a,b){return so==="name"?a.name.localeCompare(b.name):
    so==="chg"?(b.value_change_pct==null?-999:b.value_change_pct)-(a.value_change_pct==null?-999:a.value_change_pct):
    so==="stocks"?(b.num_stocks||0)-(a.num_stocks||0):(b.portfolio_value_cr||0)-(a.portfolio_value_cr||0);});
  document.getElementById("itbl").innerHTML='<div class="card" style="overflow-x:auto"><table><tr><th>Investor</th><th>Type</th><th class="num">Portfolio value</th><th class="num">QoQ</th><th class="num">Stocks</th><th>Top sector</th><th>Depth</th></tr>'+
   L.map(function(i){return '<tr class="hi"><td>'+iL(i.id)+'</td><td class="sm">'+(i.type==="fii"?"FII":"Individual")+'</td>'+
    '<td class="num">'+cr(i.portfolio_value_cr)+'</td><td class="num">'+pc(i.value_change_pct)+'</td>'+
    '<td class="num">'+(i.num_stocks!=null?i.num_stocks:(i.holdings||[]).length)+'</td>'+
    '<td class="sm muted">'+((i.top_sectors||[])[0]?esc(i.top_sectors[0].name)+" "+i.top_sectors[0].pct+"%":"\u2014")+'</td>'+
    '<td class="sm">'+((i.holdings&&i.holdings.length)?'<span class="up">Full</span>':'<span class="muted">Summary</span>')+'</td></tr>';}).join("")+
   '</table></div><p class="muted">'+L.length+' investor(s) shown.</p>';};

window.rStk=function(){
  var q=((document.getElementById("sq")||{}).value||"").toLowerCase(),per=+((document.getElementById("sper")||{}).value||4),
      only=(document.getElementById("sonly")||{}).checked;
  var rising=function(s){return s.owners.filter(function(o){var v=(o.history||[]).filter(function(x){return x!=null;});
    if(v.length>=2){var n=Math.min(per,v.length-1);return v[v.length-1]-v[v.length-1-n]>1e-9;}
    return o.signal==="new"||o.signal==="added";}).length;};
  var L=Object.keys(STK).map(function(k){return STK[k];}).filter(function(s){
    return s.name.toLowerCase().indexOf(q)>=0||s.ticker.toLowerCase().indexOf(q)>=0;});
  L=L.map(function(s){var c={};for(var k in s)c[k]=s[k];c.nb=rising(s);return c;});
  if(only)L=L.filter(function(s){return s.owners.length>=2;});
  L.sort(function(a,b){return (b.owners.length-a.owners.length)||(b.nb-a.nb);});
  document.getElementById("stbl").innerHTML='<div class="card" style="overflow-x:auto"><table><tr><th>Stock</th><th>Sector</th><th class="num">Owners</th><th class="num">Ind / FII</th><th class="num">Increasing ('+per+'Q)</th><th class="num">Max stake %</th><th>Conviction</th></tr>'+
   L.slice(0,150).map(function(s){var ind=s.owners.filter(function(o){return o.type!=="fii";}).length;
    var mx=Math.max.apply(null,[0].concat(s.owners.map(function(o){return o.holding_pct||0;})));
    return '<tr class="hi"><td>'+(s.owners.length>=3?dot(G):s.owners.length>=2?dot(A):"")+sL(s.ticker,s.name)+'</td>'+
    '<td class="sm muted">'+(s.sector?cL(s.sector):"\u2014")+'</td><td class="num"><b>'+s.owners.length+'</b></td>'+
    '<td class="num sm">'+ind+" / "+(s.owners.length-ind)+'</td>'+
    '<td class="num">'+(s.nb?'<span class="up">'+s.nb+"</span>":0)+'</td><td class="num">'+(mx||"\u2014")+'</td>'+
    '<td>'+(convByTk[s.ticker]?'<span class="badge b-'+convByTk[s.ticker].band+'">'+convByTk[s.ticker].score+'</span>':'<span class="muted">\u2014</span>')+'</td></tr>';}).join("")+
   '</table></div><p class="muted">'+L.length+' stock(s) match'+(L.length>150?", showing first 150":"")+'.</p>';};

window.cons=function(tk){var s=STK[tk];if(!s)return;var per=+((document.getElementById("cper")||{}).value||4),nb=0,ns=0;
  s.owners.forEach(function(o){var v=(o.history||[]).filter(function(x){return x!=null;});
    if(v.length>=2){var n=Math.min(per,v.length-1),d=v[v.length-1]-v[v.length-1-n];if(d>1e-9)nb++;else if(d<-1e-9)ns++;}
    else if(o.signal==="new"||o.signal==="added")nb++;else if(o.signal==="trimmed"||o.signal==="exited")ns++;});
  var e=document.getElementById("consv");if(e){e.innerHTML='<span class="up">'+nb+'</span> / <span class="dn">'+ns+'</span>';
    document.getElementById("consl").textContent="increasing / reducing over "+per+"Q";}};

window.preset=function(k){var S=function(id,v){var e=document.getElementById(id);if(e)e.value=v;};
  var X=document.getElementById("f_xt");
  if(k==="crowd"){S("f_sc",0);S("f_ow",3);S("f_wt",0);S("f_st",0);X.checked=false;}
  else if(k==="convict"){S("f_sc",0);S("f_ow",1);S("f_wt",5);S("f_st",0);X.checked=false;}
  else if(k==="fresh"){S("f_sc",0);S("f_ow",1);S("f_wt",0);S("f_st",2);X.checked=false;}
  else if(k==="agree"){S("f_sc",0);S("f_ow",2);S("f_wt",0);S("f_st",0);X.checked=true;}
  else{S("f_sc",0);S("f_ow",1);S("f_wt",0);S("f_st",0);X.checked=false;}
  rScr();};

window.rScr=function(){
  var n=function(id){var e=document.getElementById(id);if(!e||e.value==="")return 0;return +e.value;};
  var sc=n("f_sc"),ow=n("f_ow"),wt=n("f_wt"),st=n("f_st"),xt=(document.getElementById("f_xt")||{}).checked;
  var L=((PAT&&PAT.conviction)||[]).filter(function(c){
    if(c.score<sc||c.owners.length<ow)return false;
    if(Math.max.apply(null,[0].concat(c.owners.map(function(o){return o.portfolio_weight_pct||0;})))<wt)return false;
    if(Math.max.apply(null,[0].concat(c.owners.map(function(o){return o.streak||0;})))<st)return false;
    if(xt&&!c.components.overlap)return false;
    return true;});
  var rows=L.map(function(c){var ind=c.owners.filter(function(o){return o.type!=="fii";}).length;
   return '<tr class="hi"><td><span class="badge b-'+c.band+'">'+c.score+'</span></td><td>'+sL(c.ticker,c.stock)+'</td>'+
   '<td class="sm muted">'+(c.sector?cL(c.sector):"\u2014")+'</td><td class="num"><b>'+c.owners.length+'</b></td>'+
   '<td class="num sm">'+ind+" / "+(c.owners.length-ind)+'</td>'+
   '<td class="num">'+Math.max.apply(null,[0].concat(c.owners.map(function(o){return o.portfolio_weight_pct||0;}))).toFixed(1)+'</td>'+
   '<td class="num">'+(Math.max.apply(null,[0].concat(c.owners.map(function(o){return o.holding_pct||0;})))||"\u2014")+'</td>'+
   '<td class="num">'+Math.max.apply(null,[0].concat(c.owners.map(function(o){return o.streak||0;})))+'</td>'+
   '<td class="muted sm">'+c.owners.slice(0,2).map(function(o){return iL(o.id);}).join(", ")+
   (c.owners.length>2?" +"+(c.owners.length-2):"")+'</td></tr>';}).join("");
  document.getElementById("scrtbl").innerHTML='<div class="card" style="overflow-x:auto"><table>'+
   '<tr><th title="Composite behavioural score">Score</th><th>Stock</th><th>Sector</th><th class="num" title="Superstars holding it">Owners</th>'+
   '<th class="num">Ind / FII</th><th class="num" title="Largest share of any one portfolio">Max weight %</th>'+
   '<th class="num" title="Largest stake in the company">Max stake %</th><th class="num" title="Consecutive quarters of increase">Streak</th><th>Held by</th></tr>'+
   rows+'</table>'+(rows?"":'<p class="muted">Nothing passes these filters. Try the Reset preset.</p>')+'</div>'+
   '<p class="muted">'+L.length+' stock(s) pass. Bands: <span class="badge b-HIGH">70+ high</span> <span class="badge b-WATCH">45\u201369 watch</span> <span class="badge b-LOW">under 45 low</span>. Scores stay low while only summary-depth data is loaded, because stake size, streaks and holding duration cannot be measured without full history.</p>';};

var TABS=[["overview","Overview"],["investors","Investors"],["stocks","Stocks"],["sectors","Sectors"],["patterns","Patterns"],["screener","Screener"],["guide","Guide"]];
function route(){
  var hs=(location.hash||"#overview").slice(1),p=hs.split("/"),v=p[0],arg=p[1];
  document.getElementById("view").innerHTML=(V[v]||V.overview)(arg);
  var sc=document.getElementById("view").querySelectorAll("script");
  for(var i=0;i<sc.length;i++)eval(sc[i].textContent);
  var act=v==="inv"?"investors":v==="stk"?"stocks":v==="sec"?"sectors":v;
  document.getElementById("nav").innerHTML=TABS.map(function(t){return '<button class="'+(t[0]===act?"active":"")+
    '" onclick="go(\''+t[0]+'\')">'+t[1]+'</button>';}).join("");
  window.scrollTo(0,0);}
window.addEventListener("hashchange",route);
document.getElementById("meta").textContent=(SNAP.meta.quarter_label||"")+" \u00b7 built "+(SNAP.meta.generated_at||"").slice(0,10)+
  " \u00b7 "+SNAP.investors.length+" investors \u00b7 source: Trendlyne superstar filings";
route();
</script></body></html>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot"); ap.add_argument("-p", "--patterns", default=None)
    ap.add_argument("-c", "--changes", default=None); ap.add_argument("-o", "--output", default="dashboard.html")
    a = ap.parse_args()
    snap = json.load(open(a.snapshot))
    pat = json.load(open(a.patterns)) if a.patterns else None
    chg = json.load(open(a.changes)) if a.changes else None
    html = (TEMPLATE.replace("__SNAP__", json.dumps(snap))
                    .replace("__PAT__", json.dumps(pat))
                    .replace("__CHG__", json.dumps(chg)))
    open(a.output, "w").write(html)
    print("Wrote %s (%d investors, patterns=%s)" % (a.output, len(snap["investors"]), "yes" if pat else "no"))


if __name__ == "__main__":
    sys.exit(main())
