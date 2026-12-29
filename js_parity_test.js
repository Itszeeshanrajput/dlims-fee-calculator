#!/usr/bin/env node
/* Golden parity test: extracts the PURE block from index.html and checks it
   against the same expected values as the Python suite (ground truth
   Rs. 15,620 incl. Rs. 15 transaction tax, fine boundaries, vehicle fixes). Run: node js_parity_test.js */
"use strict";
const fs = require("fs"), path = require("path");
const here = __dirname;
const html = fs.readFileSync(path.join(here, "index.html"), "utf8");
const m = html.match(/\/\*PURE-START\*\/([\s\S]*?)\/\*PURE-END\*\//);
if (!m) { console.error("PURE block not found"); process.exit(1); }
const data = JSON.parse(fs.readFileSync(path.join(here, "dlims_fee_data.json"), "utf8"));
const api = new Function(m[1] + ";return {licenceCalc,vehicleRegCalc,vehicleTransferCalc,resolveParts,duplicateFeeFor};")();
let fails = 0;
function eq(label, got, want) {
  if (got !== want) { console.error(`FAIL ${label}: got ${got} want ${want}`); fails++; }
}
function throws(label, fn) { try { fn(); console.error(`FAIL ${label}: did not throw`); fails++; } catch (e) {} }
// Ground truth
let r = api.licenceCalc(data, {category:"M/Cycle+Car/Jeep",expiry:"2024-10-15",asOf:"2026-12-30",years:5,facilitator:true,courier:true});
eq("ground fine", r.fine, 7425); eq("ground system", r.system, 15); eq("ground total", r.total, 15620);
eq("ground total systemFee 0", api.licenceCalc(data,{category:"M/Cycle+Car/Jeep",expiry:"2024-10-15",asOf:"2026-12-30",years:5,facilitator:true,courier:true,systemFee:0}).total, 15605);
let demo = api.licenceCalc(data,{category:"Car/Jeep",expiry:"2025-01-27",asOf:"2026-12-30",years:5,facilitator:true,courier:true});
eq("demo fine", demo.fine, 4725); eq("demo total", demo.total, 12920);
// Demo copy list totals 1-5 years (Rs. 15 transaction tax included)
[7520,8870,10220,11570,12920].forEach((want,i)=>
  eq("demo copy "+(i+1)+"y", api.licenceCalc(data,{category:"Car/Jeep",expiry:"2025-01-27",asOf:"2026-12-30",years:i+1,facilitator:true,courier:true}).total, want));
eq("demo diffDays", demo.diffDays, 702);
// Copy/WhatsApp text must stay minimal: no disclaimer/PSID/breakdown in quoteText
const qBody = html.slice(html.indexOf("function quoteText"), html.indexOf("async function copyText"));
for (const bad of ['t("disclaimer")','t("psid','t("notChallan")','t("quoteHead")','t("licenseFee")'])
  if (qBody.includes(bad)) { console.error("FAIL quoteText contains "+bad); fails++; }
// Boundaries (car 1350)
const bounds = [["2024-11-14",0],["2024-11-15",675],["2025-01-13",675],["2025-01-14",1350],
  ["2025-10-15",3375],["2025-11-14",3375],["2025-11-15",4050],["2026-10-15",6750],["2027-10-15",10125]];
for (const [asOf, want] of bounds)
  eq("fine "+asOf, api.licenceCalc(data,{category:"Car/Jeep",expiry:"2024-10-15",asOf,years:1}).fine, want);
eq("feb29", api.licenceCalc(data,{category:"Car/Jeep",expiry:"2024-02-29",asOf:"2025-02-28",years:1}).fine, 3375);
eq("bike fine", api.licenceCalc(data,{category:"bike",expiry:"2024-10-15",asOf:"2026-12-30",years:1}).fine, 2475);
eq("duplicate bike+car", api.duplicateFeeFor(data,["M/Cycle","Car/Jeep"]), 200);
eq("invalid carriage status", api.licenceCalc(data,{category:"Invalid Carriage",expiry:"2020-01-01",asOf:"2026-12-30",years:1}).statusCode, "free");
throws("intl years 5", () => api.licenceCalc(data,{category:"Car/Jeep",expiry:"2024-10-15",years:5,service:"international"}));
throws("bad date", () => api.licenceCalc(data,{category:"Car/Jeep",expiry:"2024-02-30",years:1}));
throws("unknown part", () => api.resolveParts(data,"Car/Jeep+Foo"));
// Vehicle parity with Python
const reg = {type:"car",cc:1300,value:4500000,isFiler:true,delayDays:0,evKw:100,evKwh:55,weight:3000,
  whtPaid:false,cvtPaid:false,includeToken:true,lumpSum:false,leased:false,postal:false,dvrs:false,dastak:false,platform:true};
eq("reg 1300 total", api.vehicleRegCalc(reg).total_fee, 175015);
eq("reg half-up", api.vehicleRegCalc({...reg,type:"rickshaw",cc:0,value:250}).provincial_reg_fee, 3);
eq("ev hpa eff cc", api.vehicleRegCalc({...reg,type:"ev_car",cc:0,value:6500000,evKwh:60,leased:true}).hpa_fee, 18150);
const tr = {type:"car",cc:1300,isFiler:true,age:2,delayDays:10,evKw:100,evValue:6000000,
  biometric:"pak_id",toForm:true,preReg:false,leased:false,postal:false,dastak:false,platform:true};
eq("transfer total", api.vehicleTransferCalc(tr).total_fee, 16690);
eq("transfer age9 LTT", api.vehicleTransferCalc({...tr,cc:1000,age:9}).ltt_transfer_fee, 2000);
eq("ev_bike late", api.vehicleTransferCalc({...tr,type:"ev_bike",cc:0,delayDays:75}).late_penalty, 2000);
throws("reg cc0 car", () => api.vehicleRegCalc({...reg,cc:0}));
throws("reg unknown type", () => api.vehicleRegCalc({...reg,type:"foo"}));
if (fails) { console.error(fails + " parity failure(s)"); process.exit(1); }
console.log("JS parity: all golden cases pass");
