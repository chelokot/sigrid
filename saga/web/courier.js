const socket = new WebSocket(`ws://${location.host}/camera`);
socket.binaryType = "arraybuffer";
const waiting = [];

socket.onopen = () => postMessage(null);
socket.onmessage = () => { const buffer = waiting.shift(); postMessage(buffer, [buffer]); };
onmessage = ({ data }) => { waiting.push(data); socket.send(data); };
