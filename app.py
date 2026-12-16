import base64, io, json, os, sys, threading, time, urllib.request, urllib.error, zipfile
from datetime import datetime
from http.server import HTTPServer, SimpleHTTPRequestHandler

BASE = os.path.dirname(os.path.abspath(__file__))
MEM = os.path.join(BASE, 'memory')
SKILLS = os.path.join(BASE, 'skills')
REFS = os.path.join(BASE, 'references')
for d in (MEM, SKILLS, REFS): os.makedirs(d, exist_ok=True)

DOCS_FILE = os.path.join(MEM, 'documents_state.json')
PROF_FILE = os.path.join(MEM, 'profile_memory.json')
HIST_FILE = os.path.join(MEM, 'feedback_history.json')
REFS_FILE = os.path.join(MEM, 'references.json')
RULES_FILE = os.path.join(MEM, 'learned_rules.json')
CFG_FILE = os.path.join(MEM, 'ai_config.json')
SCORES_FILE = os.path.join(MEM, 'model_scores.json')
STYLE_FILE = os.path.join(MEM, 'writing_style.json')
VOICE_FILE = os.path.join(MEM, 'voice_lab.json')
TPL_FILE = os.path.join(MEM, 'resume_templates.json')
CLOUD_FILE = os.path.join(MEM, 'cloud_sync.json')

class CareerStudioHandler(SimpleHTTPRequestHandler):
    def _send_json(self, data, code=200):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def _list_skills(self):
        out = []
        for fn in sorted(os.listdir(SKILLS)):
            if fn.endswith(('.md', '.txt')):
                with open(os.path.join(SKILLS, fn), 'r', encoding='utf-8', errors='ignore') as f:
                    out.append({'name': fn, 'content': f.read()})
        return out

    def _read_json(self, path, default):
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f: return json.load(f)
        return default

    def do_GET(self):
        if self.path == '/api/export-kit.zip':
            buf = io.BytesIO()
            readme = "# Career Writer Studio\n\nLocal-first AI Resume, CV & SOP workbench.\n\n## Quick Start\n```bash\npython3 app.py\n# Open http://localhost:8081\n```\n\n## Cloud Memory\nUse **☁️ Cloud Sync** in the top bar to sync your private `memory/` folder to a private GitHub repo or Google Drive.\n"
            gitignore = "memory/\n__pycache__/\n*.pyc\n.DS_Store\n"
            with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
                z.write(os.path.join(BASE, 'app.py'), 'app.py')
                z.write(os.path.join(BASE, 'index.html'), 'index.html')
                z.writestr('README.md', readme)
                z.writestr('.gitignore', gitignore)
            raw = buf.getvalue()
            self.send_response(200)
            self.send_header('Content-Type', 'application/zip')
            self.send_header('Content-Disposition', 'attachment; filename="Career_Writer_Studio_Kit.zip"')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == '/api/state':
            return self._send_json({
                'docs': self._read_json(DOCS_FILE, {}),
                'profile': self._read_json(PROF_FILE, {}),
                'history': self._read_json(HIST_FILE, []),
                'skills': self._list_skills(),
                'references': self._read_json(REFS_FILE, {'links': [], 'files': []}),
                'learned_rules': self._read_json(RULES_FILE, []),
                'model_scores': self._read_json(SCORES_FILE, {}),
                'writing_style': self._read_json(STYLE_FILE, []),
                'voice_lab': self._read_json(VOICE_FILE, {'enabled': True, 'answers': [], 'dims': {'formal': 60, 'serious': 70, 'direct': 65, 'enthusiastic': 45, 'rhythm': 60}, 'words': [], 'round': 0}),
                'templates': self._read_json(TPL_FILE, []),
                'cloud_sync': self._read_json(CLOUD_FILE, {'provider': 'github', 'repo': '', 'token': '', 'drive_path': ''}),
                'ai_config': self._read_json(CFG_FILE, {'provider':'ollama','base_url':'http://localhost:11434/v1/chat/completions','model':'llama3.2','api_key':''}),
            })
        super().do_GET()

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length).decode('utf-8'))
        if self.path == '/api/update':
            raw = base64.b64decode(body.get('b64', ''))
            updated = []
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                for name in z.namelist():
                    bn = os.path.basename(name)
                    if bn in ('app.py', 'index.html'):
                        with open(os.path.join(BASE, bn), 'wb') as out:
                            out.write(z.read(name))
                        updated.append(bn)
            self._send_json({'status': 'updated', 'files': updated, 'restarting': 'app.py' in updated})
            if 'app.py' in updated:
                threading.Thread(target=lambda: (time.sleep(0.6), os.execv(sys.executable, [sys.executable] + sys.argv)), daemon=True).start()
            return
        if self.path == '/api/save':
            with open(DOCS_FILE, 'w', encoding='utf-8') as f: json.dump(body, f, indent=2, ensure_ascii=False)
            return self._send_json({'status': 'saved'})
        if self.path == '/api/test-ai':
            url = body.get('base_url', '').strip()
            model = body.get('model', '').strip()
            key = body.get('api_key', '').strip()
            req_body = json.dumps({'model': model, 'messages': [{'role': 'user', 'content': 'Reply with just OK'}]}).encode('utf-8')
            headers = {'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
            if key: headers['Authorization'] = f'Bearer {key}'
            try:
                req = urllib.request.Request(url, data=req_body, headers=headers, method='POST')
                with urllib.request.urlopen(req, timeout=90) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    return self._send_json({'ok': True, 'reply': (data['choices'][0]['message'].get('content') or data['choices'][0]['message'].get('reasoning_content') or 'Connected!')})
            except urllib.error.HTTPError as e:
                err_body = e.read().decode('utf-8', errors='ignore')[:300]
                return self._send_json({'ok': False, 'error': f'HTTP {e.code}: {err_body}'})
            except Exception as e:
                return self._send_json({'ok': False, 'error': str(e) or repr(e)})
        if self.path == '/api/export-kit':
            import shutil
            readme = "# Career Writer Studio\n\nLocal-first AI Resume, CV & SOP workbench.\n\n## Quick Start\n```bash\npython3 app.py\n# Open http://localhost:8081\n```\n\n## Cloud Memory\nUse **☁️ Cloud Sync** in the top bar to sync your private `memory/` folder to a private GitHub repo or Google Drive.\n"
            gitignore = "memory/\n__pycache__/\n*.pyc\n.DS_Store\n"
            files = {
                'app.py': open(os.path.join(BASE, 'app.py'), 'rb').read(),
                'index.html': open(os.path.join(BASE, 'index.html'), 'rb').read(),
                'README.md': readme.encode('utf-8'),
                '.gitignore': gitignore.encode('utf-8')
            }
            target = body.get('target', 'github')
            if target == 'drive':
                dp = os.path.expanduser(body.get('drive_path', '').strip())
                if not dp: return self._send_json({'error': 'Enter your Google Drive folder path first.'})
                os.makedirs(dp, exist_ok=True)
                for fn, data in files.items():
                    with open(os.path.join(dp, fn), 'wb') as out: out.write(data)
                return self._send_json({'status': 'ok', 'files': list(files.keys())})
            if target == 'github':
                repo = body.get('repo', '').strip().replace('https://github.com/', '').replace('http://github.com/', '').strip('/').removesuffix('.git')
                tok = body.get('token', '').strip()
                if not repo or not tok: return self._send_json({'error': 'Enter GitHub repo (owner/repo) and token first.'})
                hdrs = {'Authorization': f'token {tok}', 'User-Agent': 'CareerWriterStudio', 'Accept': 'application/vnd.github.v3+json', 'Content-Type': 'application/json'}
                try:
                    for fn, data in files.items():
                        url = f'https://api.github.com/repos/{repo}/contents/{fn}'
                        sha = None
                        try: sha = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=15).read()).get('sha')
                        except Exception: pass
                        payload = {'message': f'Publish {fn}', 'content': base64.b64encode(data).decode()}
                        if sha: payload['sha'] = sha
                        urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(payload).encode(), headers=hdrs, method='PUT'), timeout=20)
                    return self._send_json({'status': 'ok', 'files': list(files.keys())})
                except urllib.error.HTTPError as e:
                    return self._send_json({'error': f'GitHub HTTP {e.code}: {e.reason} (check repo name & token repo scope)'})
                except Exception as e:
                    return self._send_json({'error': f'Upload failed: {str(e) or repr(e)}'})
        if self.path == '/api/cloud-sync':
            import shutil
            cfg = self._read_json(CLOUD_FILE, {'provider': 'github', 'repo': '', 'token': '', 'drive_path': ''})
            act = body.get('action', 'save')
            if act in ('gdrive_api_push', 'gdrive_api_pull'):
                gtok = body.get('google_token', cfg.get('google_token', '')).strip()
                if not gtok: return self._send_json({'error': 'Click "Sign in with Google" first.'})
                hdrs = {'Authorization': f'Bearer {gtok}', 'User-Agent': 'CareerWriterStudio'}
                q = urllib.request.quote("name='Career_Writer_Studio_Memory.json' and trashed=false")
                lst = json.loads(urllib.request.urlopen(urllib.request.Request(f'https://www.googleapis.com/drive/v3/files?q={q}&fields=files(id,name)', headers=hdrs), timeout=15).read()).get('files', [])
                if act == 'gdrive_api_push':
                    bundle = {fn: self._read_json(os.path.join(MEM, fn), {}) for fn in os.listdir(MEM) if fn.endswith('.json') and fn != 'cloud_sync.json'}
                    raw = json.dumps(bundle, indent=2).encode('utf-8')
                    if lst:
                        fid = lst[0]['id']
                        req = urllib.request.Request(f'https://www.googleapis.com/upload/drive/v3/files/{fid}?uploadType=media', data=raw, headers={**hdrs, 'Content-Type': 'application/json'}, method='PATCH')
                        urllib.request.urlopen(req, timeout=20)
                    else:
                        meta = json.dumps({'name': 'Career_Writer_Studio_Memory.json', 'mimeType': 'application/json'}).encode('utf-8')
                        b = b'---cwsbound'
                        mp = b'--' + b + b'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n' + meta + b'\r\n--' + b + b'\r\nContent-Type: application/json\r\n\r\n' + raw + b'\r\n--' + b + b'--'
                        req = urllib.request.Request('https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart', data=mp, headers={**hdrs, 'Content-Type': 'multipart/related; boundary=---cwsbound'}, method='POST')
                        urllib.request.urlopen(req, timeout=20)
                    return self._send_json({'status': 'ok', 'files': list(bundle.keys())})
                else:
                    if not lst: return self._send_json({'error': 'No Career_Writer_Studio_Memory.json found in your Google Drive yet.'})
                    fid = lst[0]['id']
                    bundle = json.loads(urllib.request.urlopen(urllib.request.Request(f'https://www.googleapis.com/drive/v3/files/{fid}?alt=media', headers=hdrs), timeout=20).read())
                    for fn, data in bundle.items():
                        if fn.endswith('.json') and fn != 'cloud_sync.json':
                            with open(os.path.join(MEM, fn), 'w', encoding='utf-8') as out: json.dump(data, out, indent=2)
                    return self._send_json({'status': 'ok', 'files': list(bundle.keys())})
            if act == 'detect_drive':
                import glob
                cands = [
                    os.path.expanduser('~/Google Drive/My Drive'),
                    os.path.expanduser('~/Google Drive'),
                    'G:/My Drive', 'H:/My Drive',
                    *glob.glob(os.path.expanduser('~/Library/CloudStorage/GoogleDrive-*/My Drive'))
                ]
                found = next((p for p in cands if os.path.isdir(p)), '')
                if found:
                    target = os.path.join(found, 'Career_Writer_Studio_Memory')
                    os.makedirs(target, exist_ok=True)
                    cfg['drive_path'] = target
                    with open(CLOUD_FILE, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=2)
                    return self._send_json({'status': 'ok', 'drive_path': target})
                return self._send_json({'error': 'Google Drive Desktop folder not found on this machine. Install Google Drive Desktop or paste your folder path.'})
            if act == 'save':
                cfg.update({k: body.get(k, cfg.get(k, '')) for k in ('provider', 'repo', 'token', 'drive_path', 'google_client_id', 'google_token')})
                with open(CLOUD_FILE, 'w', encoding='utf-8') as f: json.dump(cfg, f, indent=2)
                return self._send_json({'status': 'saved', 'cloud_sync': cfg})
            if act in ('drive_push', 'drive_pull'):
                dp = os.path.expanduser(body.get('drive_path', cfg.get('drive_path', '')).strip())
                if not dp: return self._send_json({'error': 'Enter your Google Drive synced folder path first.'})
                os.makedirs(dp, exist_ok=True)
                src, dst = (MEM, dp) if act == 'drive_push' else (dp, MEM)
                copied = []
                for fn in os.listdir(src):
                    if fn.endswith('.json') and fn != 'cloud_sync.json':
                        shutil.copy2(os.path.join(src, fn), os.path.join(dst, fn))
                        copied.append(fn)
                return self._send_json({'status': 'ok', 'files': copied})
            if act in ('gh_push', 'gh_pull'):
                repo = body.get('repo', cfg.get('repo', '')).strip().replace('https://github.com/', '').replace('http://github.com/', '').strip('/').removesuffix('.git')
                tok = body.get('token', cfg.get('token', '')).strip()
                if not repo or not tok: return self._send_json({'error': 'Enter GitHub repo (owner/repo) and token first.'})
                hdrs = {'Authorization': f'token {tok}', 'User-Agent': 'CareerWriterStudio', 'Accept': 'application/vnd.github.v3+json', 'Content-Type': 'application/json'}
                synced = []
                if act == 'gh_push':
                    for fn in os.listdir(MEM):
                        if not fn.endswith('.json') or fn == 'cloud_sync.json': continue
                        url = f'https://api.github.com/repos/{repo}/contents/memory/{fn}'
                        sha = None
                        try:
                            sha = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=15).read()).get('sha')
                        except Exception: pass
                        payload = {'message': f'Sync {fn}', 'content': base64.b64encode(open(os.path.join(MEM, fn), 'rb').read()).decode()}
                        if sha: payload['sha'] = sha
                        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=hdrs, method='PUT')
                        urllib.request.urlopen(req, timeout=20)
                        synced.append(fn)
                    return self._send_json({'status': 'ok', 'files': synced})
                else:
                    url = f'https://api.github.com/repos/{repo}/contents/memory'
                    items = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=15).read())
                    for it in items:
                        if it.get('name', '').endswith('.json') and it['name'] != 'cloud_sync.json':
                            raw = urllib.request.urlopen(urllib.request.Request(it['download_url'], headers=hdrs), timeout=15).read()
                            with open(os.path.join(MEM, it['name']), 'wb') as out: out.write(raw)
                            synced.append(it['name'])
                    return self._send_json({'status': 'ok', 'files': synced})
        if self.path == '/api/voice-lab':
            vl = self._read_json(VOICE_FILE, {'enabled': True, 'answers': [], 'dims': {'formal': 60, 'serious': 70, 'direct': 65, 'enthusiastic': 45, 'rhythm': 60}, 'words': [], 'round': 0})
            act = body.get('action', 'submit')
            if act == 'toggle':
                vl['enabled'] = bool(body.get('enabled', True))
            elif act == 'correct':
                vl['dims'] = body.get('dims', vl['dims'])
            elif act == 'blend':
                vl['blend'] = int(body.get('blend', 75))
            elif act == 'submit':
                new_ans = [a for a in body.get('answers', []) if a.get('text', '').strip()]
                vl['answers'].extend(new_ans)
                vl['round'] = vl.get('round', 0) + 1
                all_txt = ' '.join(a.get('text', '') for a in vl['answers'])
                low = all_txt.lower()
                words = [w.strip('.,!?;:()[]"') for w in low.split() if len(w.strip('.,!?;:()[]"')) >= 5]
                stop = {'about','their','there','which','would','could','should','where','these','those','being','while','after','before','through','between','because'}
                freq = {}
                for w in words:
                    if w.isalpha() and w not in stop: freq[w] = freq.get(w, 0) + 1
                # Combine Voice Lab answers + uploaded writing samples for rich vocabulary, sentiment & modulation
                extra_txt = ' '.join(s.get('text', '') for s in self._read_json(STYLE_FILE, []))
                corpus = (all_txt + ' ' + extra_txt).strip()
                c_low = corpus.lower()
                c_words = [w.strip('.,!?;:()[]"') for w in c_low.split() if len(w.strip('.,!?;:()[]"')) >= 4]
                for w in c_words:
                    if w.isalpha() and w not in stop: freq[w] = freq.get(w, 0) + 1
                vl['words'] = [k for k, _ in sorted(freq.items(), key=lambda x: -x[1])[:12]]
                vl['vocab_top25'] = [k for k, _ in sorted(freq.items(), key=lambda x: -x[1])[:25]]
                # Extract recurring 2-word phrases (bigrams)
                bg = {}
                clean_toks = [w.strip('.,!?;:()[]"') for w in c_low.split() if w.strip('.,!?;:()[]"').isalpha()]
                for a, b in zip(clean_toks, clean_toks[1:]):
                    if len(a) >= 4 and len(b) >= 4 and a not in stop and b not in stop:
                        p = f"{a} {b}"; bg[p] = bg.get(p, 0) + 1
                vl['phrases'] = [k for k, c in sorted(bg.items(), key=lambda x: -x[1])[:10] if c >= 2]
                sents = [s.strip() for s in corpus.replace('!', '.').replace('?', '.').split('.') if s.strip()]
                lens = [len(s.split()) for s in sents] or [12]
                avg_len = sum(lens) / len(lens)
                short_pct = round(100 * sum(1 for x in lens if x <= 12) / len(lens))
                pos_hits = sum(c_low.count(x) for x in ('value','impact','solve','clear','growth','build','deliver','trust','help','strong'))
                ana_hits = sum(c_low.count(x) for x in ('data','market','process','system','model','metric','analysis','strategy','pipeline','structure'))
                vl['modulation'] = {
                    'total_words_learned': len(clean_toks),
                    'avg_sentence_words': round(avg_len, 1),
                    'short_punch_pct': short_pct,
                    'sentiment_balance': 'analytical-pragmatic' if ana_hits >= pos_hits else 'value-relational',
                    'blend_pct': vl.get('blend', 75)
                }
                vl['dims'] = {
                    'formal': min(95, max(20, int(55 + (avg_len - 12) * 2))),
                    'serious': min(95, max(25, 78 - all_txt.count('!') * 8)),
                    'direct': min(95, max(25, 80 - int(avg_len * 1.2))),
                    'enthusiastic': min(95, max(20, 38 + all_txt.count('!') * 10 + sum(low.count(x) for x in ('excited','love','great','impact','drive')) * 6)),
                    'rhythm': min(95, max(20, int(100 - min(75, avg_len * 3.2))))
                }
            with open(VOICE_FILE, 'w', encoding='utf-8') as f: json.dump(vl, f, indent=2)
            return self._send_json({'voice_lab': vl})
        if self.path == '/api/templates':
            import xml.etree.ElementTree as ET
            tpls = self._read_json(TPL_FILE, [])
            act = body.get('action', 'add')
            if act == 'delete':
                tpls = [t for t in tpls if t.get('id') != body.get('id')]
            else:
                fname = os.path.basename(body.get('file_name', 'template.docx'))
                tname = body.get('name', '').strip() or os.path.splitext(fname)[0]
                raw = base64.b64decode(body.get('b64', '')) if body.get('b64') else b''
                style = {'font': 'Calibri, Arial, sans-serif', 'accent': '#0f172a', 'pad': '10mm 12mm', 'h2border': '1.5px solid #0f172a', 'note': 'Editable Word layout'}
                if fname.lower().endswith('.docx') and raw:
                    try:
                        with zipfile.ZipFile(io.BytesIO(raw)) as z:
                            st_xml = z.read('word/styles.xml').decode('utf-8', errors='ignore') if 'word/styles.xml' in z.namelist() else ''
                            for fnt in ('Georgia', 'Arial', 'Times New Roman', 'Garamond', 'Helvetica', 'Verdana', 'Cambria', 'Calibri'):
                                if fnt.lower() in st_xml.lower():
                                    style['font'] = f"'{fnt}', sans-serif"; break
                    except Exception: pass
                elif fname.lower().endswith('.pdf'):
                    style = {'font': 'Georgia, serif', 'accent': '#1e3a8a', 'pad': '10mm 13mm', 'h2border': '1.5px solid #1e3a8a', 'note': 'PDF visual reference paired with editable Executive Serif layout'}
                tpls.append({'id': f'tpl-{len(tpls)+1}-{abs(hash(tname))%9999}', 'name': tname, 'file_name': fname, 'style': style})
            with open(TPL_FILE, 'w', encoding='utf-8') as f: json.dump(tpls, f, indent=2)
            return self._send_json({'templates': tpls})
        if self.path == '/api/writing-style':
            import xml.etree.ElementTree as ET
            samples = self._read_json(STYLE_FILE, [])
            if body.get('action') == 'delete':
                samples = [s for s in samples if s.get('name') != body.get('name')]
            else:
                fname = os.path.basename(body.get('name', 'sample.txt'))
                raw = base64.b64decode(body.get('b64', ''))
                text = ''
                if fname.lower().endswith('.docx'):
                    try:
                        with zipfile.ZipFile(io.BytesIO(raw)) as z:
                            xml = ET.fromstring(z.read('word/document.xml'))
                            text = ' '.join(t.text for t in xml.iter() if t.tag.endswith('}t') and t.text)
                    except Exception: text = ''
                elif fname.lower().endswith('.pdf'):
                    try:
                        import fitz
                        doc = fitz.open(stream=raw, filetype='pdf')
                        text = '\n'.join(p.get_text() for p in doc)
                    except Exception:
                        text = raw.decode('latin-1', errors='ignore')
                else:
                    text = raw.decode('utf-8', errors='ignore')
                text = ' '.join(text.split())[:6000]
                samples = [s for s in samples if s.get('name') != fname]
                samples.append({'name': fname, 'excerpt': text[:220], 'text': text})
            with open(STYLE_FILE, 'w', encoding='utf-8') as f: json.dump(samples, f, indent=2)
            return self._send_json({'writing_style': samples})
        if self.path == '/api/rate-model':
            scores = self._read_json(SCORES_FILE, {})
            key = body.get('model_key', 'unknown')
            vote = int(body.get('vote', 0))
            rec = scores.get(key, {'up': 0, 'down': 0, 'score': 0})
            if vote > 0: rec['up'] += 1
            elif vote < 0: rec['down'] += 1
            rec['score'] = rec['up'] - rec['down']
            scores[key] = rec
            with open(SCORES_FILE, 'w', encoding='utf-8') as f: json.dump(scores, f, indent=2)
            return self._send_json({'model_scores': scores})
        if self.path == '/api/ai-config':
            with open(CFG_FILE, 'w', encoding='utf-8') as f: json.dump(body, f, indent=2, ensure_ascii=False)
            return self._send_json({'status': 'saved', 'ai_config': body})
        if self.path == '/api/skills/delete':
            name = os.path.basename(body.get('name', ''))
            p = os.path.join(SKILLS, name)
            if os.path.exists(p): os.remove(p)
            return self._send_json({'status': 'deleted', 'skills': self._list_skills()})
        if self.path == '/api/skills':
            name = os.path.basename(body.get('name', 'custom-skill.md').strip())
            if not name.endswith(('.md', '.txt')): name += '.md'
            with open(os.path.join(SKILLS, name), 'w', encoding='utf-8') as f: f.write(body.get('content', ''))
            return self._send_json({'status': 'saved', 'skills': self._list_skills()})
        if self.path == '/api/references/link':
            refs = self._read_json(REFS_FILE, {'links': [], 'files': []})
            refs['links'].append({'title': body.get('title', 'Reference'), 'url': body.get('url', '')})
            with open(REFS_FILE, 'w', encoding='utf-8') as f: json.dump(refs, f, indent=2, ensure_ascii=False)
            return self._send_json({'references': refs})
        if self.path == '/api/references/file':
            name = os.path.basename(body.get('name', 'reference.pdf'))
            raw = base64.b64decode(body.get('b64', ''))
            with open(os.path.join(REFS, name), 'wb') as f: f.write(raw)
            refs = self._read_json(REFS_FILE, {'links': [], 'files': []})
            if name not in refs['files']: refs['files'].append(name)
            with open(REFS_FILE, 'w', encoding='utf-8') as f: json.dump(refs, f, indent=2, ensure_ascii=False)
            return self._send_json({'references': refs})
        if self.path == '/api/rules':
            rules = self._read_json(RULES_FILE, [])
            rule = body.get('rule', '').strip()
            if rule: rules.append({'timestamp': datetime.now().isoformat(timespec='seconds'), 'rule': rule})
            with open(RULES_FILE, 'w', encoding='utf-8') as f: json.dump(rules, f, indent=2, ensure_ascii=False)
            return self._send_json({'learned_rules': rules})
        if self.path == '/api/feedback':
            hist = self._read_json(HIST_FILE, [])
            hist.append({
                'timestamp': datetime.now().isoformat(timespec='seconds'),
                'active_doc': body.get('active_doc', 'resume'),
                'message': body.get('message', ''),
                'comments': body.get('comments', []),
                'active_skills': body.get('active_skills', []),
            })
            with open(HIST_FILE, 'w', encoding='utf-8') as f: json.dump(hist, f, indent=2, ensure_ascii=False)
            # Multi-API Automatic Failover Router (tries each configured API in order)
            cfg = self._read_json(CFG_FILE, {})
            pool = cfg.get('pool') if isinstance(cfg, dict) and isinstance(cfg.get('pool'), list) and len(cfg.get('pool')) > 0 else ([cfg] if cfg.get('base_url') else [])
            if body.get('run_live_ai') and pool:
                prof = self._read_json(PROF_FILE, {})
                rules = self._read_json(RULES_FILE, [])
                active_skill_texts = [s['content'][:2500] for s in self._list_skills() if s['name'] in body.get('active_skills', [])]
                sys_prompt = (
                    "You are Rohan Maria Das's personal executive career & resume coach. "
                    "When the user asks to modify or rewrite the document, give a brief 2-line summary of your changes, "
                    "then output the COMPLETE updated HTML of the document (keeping contenteditable=\"true\" on h1/h2/p/li/div tags) "
                    "wrapped strictly between <<<UPDATED_DOC>>> and <<<END_DOC>>> markers. "
                    "Follow his exact Career DNA and writing rules strictly (NO em-dashes, grounded human voice, no GPA, no unverified skills).\n"
                    f"PROFILE MEMORY:\n{json.dumps(prof, ensure_ascii=False)}\n"
                    f"LEARNED RULES:\n{json.dumps(rules, ensure_ascii=False)}\n"
                    "ACTIVE SKILLS:\n" + "\n---\n".join(active_skill_texts)
                )
                user_prompt = (
                    f"Active Document: {body.get('active_doc')}\n"
                    f"Pinned Comments: {json.dumps(body.get('comments', []), ensure_ascii=False)}\n"
                    f"User Request: {body.get('message', '')}\n"
                    f"Current Document HTML:\n{body.get('doc_html', body.get('doc_text', ''))[:14000]}"
                )
                errors = []
                scores = self._read_json(SCORES_FILE, {})
                now_ts = time.time()
                pref = body.get('preferred_model', 'auto')
                if pref and pref != 'auto':
                    pool = sorted(pool, key=lambda e: 0 if f"{e.get('provider','api')} / {e.get('model','')}" == pref else 1)
                else:
                    # Auto-balance: skip models in credit/rate-limit cooldown, balance highest rating vs lowest recent usage
                    active = [e for e in pool if scores.get(f"{e.get('provider','api')} / {e.get('model','')}", {}).get('cooldown_until', 0) <= now_ts]
                    pool = active or pool
                    pool = sorted(pool, key=lambda e: (scores.get(f"{e.get('provider','api')} / {e.get('model','')}", {}).get('score', 0) * 3) - scores.get(f"{e.get('provider','api')} / {e.get('model','')}", {}).get('uses', 0), reverse=True)
                for entry in pool:
                    if not entry.get('base_url') or not entry.get('model'): continue
                    req_body = json.dumps({
                        'model': entry['model'],
                        'messages': [{'role': 'system', 'content': sys_prompt}, {'role': 'user', 'content': user_prompt}]
                    }).encode('utf-8')
                    headers = {'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'}
                    if entry.get('api_key'): headers['Authorization'] = f"Bearer {entry['api_key']}"
                    try:
                        req = urllib.request.Request(entry['base_url'], data=req_body, headers=headers, method='POST')
                        with urllib.request.urlopen(req, timeout=180) as resp:
                            res_data = json.loads(resp.read().decode('utf-8'))
                            reply = (res_data['choices'][0]['message'].get('content') or res_data['choices'][0]['message'].get('reasoning_content') or 'Connected!')
                            return self._send_json({'status': 'replied', 'reply': reply, 'used_model': f"{entry.get('provider','api')} / {entry['model']}"})
                    except Exception as e:
                        errors.append(f"{entry.get('provider','api')}: {str(e) or repr(e)}")
                return self._send_json({'status': 'saved_locally', 'error': ' | '.join(errors)})
            return self._send_json({'status': 'queued_for_ai', 'count': len(hist)})
        self.send_response(404); self.end_headers()

if __name__ == '__main__':
    os.chdir(BASE)
    print("Rohan Career Studio running at http://localhost:8081")
    HTTPServer(('0.0.0.0', 8081), CareerStudioHandler).serve_forever()
