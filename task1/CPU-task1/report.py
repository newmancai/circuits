import csv,json
from pathlib import Path
with open('comparison.csv',encoding='utf-8-sig') as f:data=list(csv.DictReader(f))
page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>稀疏 LU  ·  Xeon 8558 与 H200</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1110px;padding:35px 24px;background:#f3f6f8;color:#162c3d;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}h1{line-height:1.28;letter-spacing:-1px;font-size:32px;margin:10px 0}
small{color:#356584;font-size:13px;font-weight:600;letter-spacing:1.5px}p{color:#476476}section{background:white;padding:20px;border:1px solid #dee8ed;border-radius:12px;overflow:auto}
select{font:inherit;background:white;border:1px solid #aac1cc;padding:6px;border-radius:5px;margin:5px 15px 5px 0}
table{border-collapse:collapse;width:100%;min-width:700px;font-variant-numeric:tabular-nums}td,th{padding:9px 10px;text-align:right;border-bottom:1px solid #ebf0f3}td:first-child,th:first-child{text-align:left;font-weight:600}
th{color:#546e7a;font-size:13px}tr:hover{background:#f1f7fa}.cpu{color:#116e8c}.gpu{color:#a34623}.track{width:210px;background:linear-gradient(90deg,transparent 49.8%,#9bb1bf 49.8%,#9bb1bf 50.2%,transparent 50.2%)}i{height:11px;display:block;border-radius:2px}
#stat{font-size:17px;margin:18px 0;font-weight:bold}footer{font-size:13px;color:#516f81}label{white-space:nowrap}</style>
<small>SPICE　 /　 G0010 + G0011　 /　 FP64</small><h1>一次重分解加求解，谁更快？</h1>
<p>Xeon Platinum 8558 与单张 H200，耗时单位为毫秒。每个节点取 21 轮中位数，表内取两个节点的平均。</p>
<section><label>CPU <select id="cpu"></select></label><label>GPU <select id="gpu"><option value="cuDSS08">cuDSS 0.8 匹配 · 显存内</option><option value="cuDSS08_IO">cuDSS 0.8 匹配 · 含传输</option><option value="cuDSS10">cuDSS 1.0 默认 · 显存内</option></select></label>
<div id="stat"></div>
<table><thead><tr><th>矩阵</th><th>CPU 配置</th><th class="cpu">CPU / ms</th><th class="gpu">GPU / ms</th><th style="text-align:center"><span class="cpu">CPU 更快</span>　│　<span class="gpu">GPU 更快</span></th><th>快多少</th></tr></thead><tbody id="rows"></tbody></table>
<footer>条长按快慢倍数的对数绘制，中心为持平，达到 16 倍时封顶。未通过的配置不计算倍数。小幅差异请结合逐轮数据判断。</footer></section>
<p>“逐矩阵最快”对每张矩阵事后挑出本次实测的最快 CPU 配置。fused 表示 CKTSO 合并调用。GPU 含传输时上传数值和右端项，回传解。所有配置均复用分析，反复求解同一组系数及右端项。批量吞吐单列在 concurrency.csv。</p>
<script>
const data=DATAHERE, el=id=>document.getElementById(id), labels={cpu_ms:"逐矩阵最快",klu1:"KLU 1",ckt1:"CKTSO 1",ckt8:"CKTSO 8",ckt16:"CKTSO 16",ckt32:"CKTSO 32",ckt48:"CKTSO 48",fused1:"CKTSO fused 1",fused8:"CKTSO fused 8",fused32:"CKTSO fused 32",pardiso1:"PARDISO 1",pardiso8:"PARDISO 8",pardiso32:"PARDISO 32",mumps1:"MUMPS 1"};
for(const [key,val] of Object.entries(labels))el('cpu').add(new Option(val,key));
function draw(){let a=el('cpu').value,b=el('gpu').value,n=0,sum=0,g=0;
el('rows').innerHTML=data.map(d=>{let x=+d[a],y=+d[b],r=x/y,fp=r>1,w=Math.min(50,Math.abs(Math.log2(r))*12.5);
if(!x||!y)return '<tr><td>'+d.case+'</td><td colspan="5">未通过或无成绩</td></tr>';
n++;g+=+fp;sum+=Math.log(r);
return '<tr><td>'+d.case+'</td><td>'+labels[a==='cpu_ms'?d.fastest_tested:a]+'</td><td>'+x.toFixed(3)+'</td><td>'+y.toFixed(3)+'</td><td class="track"><i style="margin-left:'+(fp?50:50-w)+'%;width:'+w+'%;background:'+(fp?'#c9653f':'#1885a4')+'"></i></td><td class="'+(fp?'gpu':'cpu')+'">'+(fp?'GPU ':'CPU ')+Math.max(r,1/r).toFixed(2)+'×</td></tr>'}).join('');
el('stat').textContent='有效 '+n+' 张　 CPU 更快 '+(n-g)+' 张　 GPU 更快 '+g+' 张　 耗时比几何平均（CPU / GPU） '+Math.exp(sum/n).toFixed(3)}
el('cpu').onchange=el('gpu').onchange=draw;draw()</script></html>"""
Path('compare.html').write_text(page.replace('DATAHERE',json.dumps(data)),encoding='utf-8')
