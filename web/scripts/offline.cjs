/* Assemble a self-contained, file:// friendly historical replay after next build. */
const fs = require('node:fs')
const path = require('node:path')
const esbuild = require('esbuild')
async function standalone() {
 const out = await esbuild.build({
  stdin: { contents: "import { createRoot } from 'react-dom/client';import Page from './app/page';createRoot(document.getElementById('app')).render(<Page/>)", loader:'tsx', resolveDir:process.cwd() },
  bundle:true,write:false,jsx:'automatic',minify:true,metafile:true,legalComments:'inline',
  define:{'process.env.NODE_ENV':'"production"', 'process.env.NEXT_PUBLIC_API_URL':'""'},
  plugins:[{name:'offline-twin',setup(b){
   b.onLoad({filter:/visuals\.tsx$/}, ({path:p})=>({loader:'tsx',contents:fs.readFileSync(p,'utf8').replace(/import dynamic .*next\/dynamic.*\n/,'').replace(/const Twin = dynamic.*\n/,"import Twin from './twin'\n")}))
  }}]
 })
 const cssRoot='.next/static/css'
 const css=fs.readdirSync(cssRoot).filter(n=>n.endsWith('.css')).map(n=>fs.readFileSync(path.join(cssRoot,n),'utf8')).join('\n').replace(/url\(\/_next\/(static\/media\/[^)]+)\)/g,(_,p)=>'url(data:font/woff2;base64,'+fs.readFileSync('.next/'+p).toString('base64')+')')
 const libs = new Set(['@fontsource-variable/inter','@fontsource-variable/manrope'])
 for(const f of Object.keys(out.metafile.inputs)){
  if(!f.startsWith('node_modules/'))continue
  const parts=f.split('/')
  libs.add(parts.slice(1,parts[1].startsWith('@')?3:2).join('/'))
 }
 const notices=[]
 for(const lib of libs){
  const dir='node_modules/'+lib
  if(!fs.existsSync(dir))continue
  for(const name of fs.readdirSync(dir).filter(n=>/^licen[sc]e|^copying|^notice/i.test(n))){
   if(fs.statSync(path.join(dir,name)).isFile()) notices.push(lib+'\n'+fs.readFileSync(path.join(dir,name),'utf8'))
  }
 }
 const html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SupplyMind AI · Offline replay</title><style>'+css+'</style></head><body><div id="app"></div><script type="text/plain" id="licenses">'+notices.join('\n').replace(/<\/script/gi,'<\\/script')+'</script><script>'+out.outputFiles[0].text.replace(/<\/script/gi,'<\\/script')+'</script></body></html>'
 fs.writeFileSync('SupplyMind_Demo.html',html)
}
standalone().catch(e=>{console.error(e);process.exit(1)})
