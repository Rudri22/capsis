import {spawnSync} from 'node:child_process';
for(const args of [['scripts/build-character.mjs'],['scripts/run-framework.mjs','build']]){
 const result=spawnSync(process.execPath,args,{stdio:'inherit'});
 if(result.status!==0)process.exit(result.status||1);
}
