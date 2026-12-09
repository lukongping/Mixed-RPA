/// <reference types="vite/client" />
interface Window{mixedRpa?:{openWorkflow:()=>Promise<{path:string;content:string}|null>;saveWorkflow:(content:string,path?:string)=>Promise<string|null>;pickRoi:()=>Promise<{x:number;y:number;width:number;height:number}|null>}}
