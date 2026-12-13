globalThis.location={href:'https://staging.example.com/'};
let calls=[];globalThis.fetch=async(u,o)=>{calls.push(u);return {status:200}};
require(process.argv[2]);
(async()=>{
 const t=async(m,u,o)=>{try{await qaFetch(m,u,o);return 'sent'}catch(e){return e.message}};
 QA_GUARD={envClass:'E1',allowedHosts:['staging.example.com'],productionHosts:['app.example.com'],fence:['/billing/dev'],perSecond:50};
 console.log(await t('GET','https://staging.example.com/api/a'));
 console.log(await t('GET','https://evil.com/'));
 console.log(await t('POST','https://staging.example.com/api/a'));
 console.log(await t('POST','https://staging.example.com/api/a',{undo:'delete'}));
 console.log(await t('POST','https://staging.example.com/dev/reset',{undo:'x'}));
 QA_GUARD.envClass='E3'; console.log(await t('POST','https://staging.example.com/api/a',{undo:'x'}));
 QA_GUARD.envClass='bogus'; console.log(await t('POST','https://staging.example.com/api/a',{undo:'x'}));
 console.log('SENT='+calls.length+' LEDGER='+__qaLedger.length);
})();
