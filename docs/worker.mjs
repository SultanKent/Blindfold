import {boot,inspect} from "./engine.mjs";
const ready = boot();
self.onmessage = async ({data:{id,train,probes,repair}}) => {
  try {
    await ready;
    postMessage({id,result:inspect(train,probes,repair)});
  } catch (e) {
    postMessage({id,error:String(e)});
  }
};
