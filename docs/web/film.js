// Writes an MP4 with the browser's own encoders. One film at a time.
import { Output, Mp4OutputFormat, BufferTarget, VideoSampleSource, VideoSample, AudioSampleSource, AudioSample,
  getFirstEncodableVideoCodec, getFirstEncodableAudioCodec } from './lib/mediabunny.min.mjs'
let film
export async function open(width, height, fps, bitrate, rate, channels) {
  const codec = await getFirstEncodableVideoCodec(['avc', 'hevc', 'vp9', 'av1'], { width, height, bitrate })
  if (!codec) throw new Error('This browser cannot write video.')
  const output = new Output({ format: new Mp4OutputFormat({ fastStart: 'in-memory' }), target: new BufferTarget() })
  const video = new VideoSampleSource({ codec, bitrate, keyFrameInterval: 2 }); output.addVideoTrack(video, { frameRate: fps })
  let audio = null
  if (rate) {
    const sound = await getFirstEncodableAudioCodec(['aac', 'opus', 'mp3'], { numberOfChannels: channels, sampleRate: rate, bitrate: 192000 })
    if (sound) { audio = new AudioSampleSource({ codec: sound, bitrate: 192000 }); output.addAudioTrack(audio) }
  }
  await output.start()
  film = { output, video, audio, width, height, fps, rate, channels, last: null }
  return codec
}
export async function frame(number, data) {
  if (data) { film.last?.close(); film.last = new VideoFrame(data, { format: 'RGBX', codedWidth: film.width, codedHeight: film.height, timestamp: 0 }) }
  const sample = new VideoSample(new VideoFrame(film.last, { timestamp: Math.round(number * 1e6 / film.fps), duration: Math.round(1e6 / film.fps) }))
  try { await film.video.add(sample) } finally { sample.close() }
}
export async function sound(at, data) {
  if (!film.audio) return
  const sample = new AudioSample({ data, format: 's16', numberOfChannels: film.channels, sampleRate: film.rate, timestamp: at })
  try { await film.audio.add(sample) } finally { sample.close() }
}
export async function end() { film.last?.close(); await film.output.finalize(); const all = new Uint8Array(film.output.target.buffer); film = null; return all }
export async function stop() { if (film) { film.last?.close(); await film.output.cancel(); film = null } }
// A sound file as 16-bit samples.
export async function heard(data, rate, channels) {
  const got = await new OfflineAudioContext(channels, 1, rate).decodeAudioData(data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength))
  const out = new Int16Array(got.length * channels)
  for (let c = 0; c < channels; c++) { const one = got.getChannelData(Math.min(c, got.numberOfChannels - 1)); for (let i = 0; i < one.length; i++) out[i * channels + c] = Math.max(-1, Math.min(1, one[i])) * 32767 }
  return new Uint8Array(out.buffer)
}
