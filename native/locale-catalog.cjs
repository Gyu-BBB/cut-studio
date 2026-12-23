'use strict';
const data=require('../static/locale.js');
try {
  if(process.argv.length!==3)throw Error();
  process.stdout.write(JSON.stringify(data.catalog(process.argv[2])));
}catch{process.exitCode=1;}
