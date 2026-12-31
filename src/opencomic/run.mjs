import AI from './official.mjs'
import sharp from 'sharp'
import path from 'node:path'
const [src,dst,variant] = process.argv.slice(2)
AI.binary=()=>path.join(import.meta.dirname,'upscayl')
AI.concurrentDaemons=0
AI.setModelsPath(path.join(import.meta.dirname,'models'))
AI.setSharp(sharp)
const s={model:'opencomic-ai-descreen-hard-'+variant+'-v4-preview',tileSize:1024,keepBigHalftone:{model:'opencomic-ai-descreen-mask-fast-v4',minSize:3,tileSize:1024,artifactRemoval:{model:'opencomic-ai-artifact-removal-fast-v4-preview',tileSize:1024}}}
await AI.pipeline(path.resolve(src),path.resolve(dst),[s])
