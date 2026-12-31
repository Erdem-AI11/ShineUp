import sweep from './sweep.mjs'
export const opt = { colorScheme: 'dark' }
export default async t => { console.log('light?', await t.py("r=w._theme_is_light, str(app.styleHints().colorScheme())")); await t.shot('q0'); await sweep(t) }
