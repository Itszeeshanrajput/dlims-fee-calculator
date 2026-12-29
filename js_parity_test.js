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
const api = new Function(m[1] + ";return {licenceCalc,duplicateCalc,vehicleRegCalc,vehicleTransferCalc,tokenCalc,resolveParts,duplicateFeeFor};")();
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
// Duplicate licence standalone (parity with calculator.calculate_duplicate)
eq("dup bike total", api.duplicateCalc(data,{category:"M/Cycle",courier:true}).total, 595);
eq("dup car dastak", api.duplicateCalc(data,{category:"Car/Jeep",courier:true,facilitator:true}).total, 1595);
eq("dup invalid fee", api.duplicateCalc(data,{category:"Invalid Carriage",courier:true}).duplicate, 0);
throws("dup unknown", () => api.duplicateCalc(data,{category:"Foo",courier:true}));
// Token renewal (parity with vehicle_calculator.calculate_token_renewal)
const tok={type:"car",cc:1300,value:4500000,isFiler:true,yearsDue:1,
  lifetimeUnpaid:false,rebate:false,dastak:false,platform:true};
eq("token bike lifetime", api.tokenCalc({...tok,type:"motorcycle",cc:125,value:0}).total_fee, 0);
eq("token car1000 lifetime", api.tokenCalc({...tok,cc:1000,value:0}).total_fee, 0);
eq("token car1000 unpaid", api.tokenCalc({...tok,cc:1000,value:0,lifetimeUnpaid:true}).total_fee, 20015);
eq("token 1300 total", api.tokenCalc(tok).total_fee, 16215);
eq("token 2000 nonfiler 2y rebate",
  api.tokenCalc({...tok,cc:2000,value:8000000,isFiler:false,yearsDue:2,rebate:true}).total_fee, 106015);
eq("token 2001 rate", api.tokenCalc({...tok,cc:2001,value:8000000}).token_per_year, 32000);
throws("token car no value", () => api.tokenCalc({...tok,value:0}));
// Transfer bike/car official fees + CVT/duplicate-reg (parity with Python)
eq("transfer bike fee", api.vehicleTransferCalc({...tr,type:"motorcycle",cc:125,age:10,delayDays:0}).provincial_transfer_fee, 910);
eq("transfer car1801 fee", api.vehicleTransferCalc({...tr,cc:1801,age:10}).provincial_transfer_fee, 18150);
const trCvt=api.vehicleTransferCalc({...tr,cc:1800,age:2,value:6000000,cvt:true,duplicateReg:true,delayDays:45});
eq("transfer cvt", trCvt.cvt_fee, 48000); eq("transfer dup reg", trCvt.duplicate_reg_fee, 500);
eq("transfer late unverified", trCvt.late_penalty_unverified, true);
// Vehicle copy must stay minimal and rows must sum: no disclaimer/PSID in vehicleQuote
const vqBody = html.slice(html.indexOf("function vehicleQuote"), html.indexOf("/* ---- forms"));
for (const bad of ['t("disclaimer")','t("psidBody")','t("notChallan")'])
  if (vqBody.includes(bad)) { console.error("FAIL vehicleQuote contains "+bad); fails++; }
// Forms filler must not persist/send: no localStorage/fetch in forms block
const formsBody = html.slice(html.indexOf("/* ---- forms"), html.indexOf("/* ---- shell"));
for (const bad of ["localStorage","fetch(","sessionStorage"])
  if (formsBody.includes(bad)) { console.error("FAIL forms block contains "+bad); fails++; }
if (fails) { console.error(fails + " parity failure(s)"); process.exit(1); }
console.log("JS parity: all golden cases pass");
