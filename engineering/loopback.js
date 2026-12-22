// One message over WSL interop. No listener, proxy, shell commands or redirects.
'use strict';
const http = require('node:http');
const fs = require('node:fs');
const spec = JSON.parse(fs.readFileSync(0,'utf8'));
if (!Number.isInteger(spec.port) || spec.port<1 || spec.port>65535 ||
    !['models','chat/completions'].includes(spec.path)) process.exit(2);
const data = spec.body===null ? null : Buffer.from(JSON.stringify(spec.body),'utf8');
const headers = data ? {'Content-Type':'application/json','Content-Length':data.length} : {};
if (spec.key) headers.Authorization = 'Bearer '+spec.key;
const alarm = setTimeout(()=>process.exit(124), spec.timeout*1000);
const req = http.request({hostname:'127.0.0.1',port:spec.port,path:'/v1/'+spec.path,
                          method:data?'POST':'GET',headers,agent:false},res=>{
    if(res.statusCode!==200){
        process.stderr.write('Strata HTTP status '+res.statusCode);
        process.exit(2);
    }
    const chunks=[];
    let size=0;
    res.on('data', chunk=>{
        size+=chunk.length;
        if(size>4*1024*1024) process.exit(3);
        chunks.push(chunk);
    });
    res.on('error',()=>process.exit(4));
    res.on('end',()=>{clearTimeout(alarm);process.stdout.write(Buffer.concat(chunks));});
});
req.on('error',e=>{process.stderr.write(String(e.code));process.exit(5);});
req.end(data);
