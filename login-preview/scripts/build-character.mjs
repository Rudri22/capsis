import {build} from 'esbuild';
await build({entryPoints:['animation-src/brand3d.js'],outfile:'public/static/login_page/capsis_identity/motion/brand3d.js',bundle:true,minify:true,format:'esm',target:'es2022',loader:{'.svg':'text'},legalComments:'eof'});
