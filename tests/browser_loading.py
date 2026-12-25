"""Offline loading/operation regression tests; never contact a printer."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from browser_navigation import slots, profiles

STATIC = Path('ams_touch/static')


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
        for width, height, mode in [(1024, 600, 'lite'), (1440, 900, 'enhanced')]:
            page = browser.new_page(viewport={'width': width, 'height': height})
            page.set_default_timeout(6000)
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('dialog', lambda d: d.accept())
            html = (STATIC/'index.html').read_text().replace('<link rel="stylesheet" href="/app.css">', '<style>'+ (STATIC/'app.css').read_text()+'</style>').replace('<script src="/mode.js"></script><script src="/app.js"></script>', '')
            page.set_content(html)
            if mode == 'enhanced':
                page.add_style_tag(content=(STATIC/'enhanced.css').read_text())
            page.evaluate('''([slots,profiles,mode])=>{
                const store={'ams-touch-view':mode,'ams-touch-layout':'compact'};
                Object.defineProperty(window,'localStorage',{value:{getItem:k=>store[k],setItem:(k,v)=>store[k]=v}});
                const add=document.head.appendChild.bind(document.head);document.head.appendChild=e=>e.tagName==='LINK'?e:add(e);
                window.requests=[];window.posts=[];
                window.respond=(url,status,body)=>{const i=window.requests.findIndex(x=>x.url===url);if(i<0)throw Error('No request '+url);const x=window.requests.splice(i,1)[0];x.status=status;x.readyState=4;x.responseText=JSON.stringify(body);x.onreadystatechange();};
                window.due=false;window.nextSync='2026-12-14T15:18:09Z';window.snapshot=(job,rows=slots)=>({slots:rows,job,catalog:{last_sync:'2026-12-14T14:48:09Z',next_sync:window.nextSync,due:window.due},csrf:'test'});
                window.profiles=profiles;
                window.XMLHttpRequest=class{open(m,u){this.url=u;this.method=m;}setRequestHeader(){}send(body){window.requests.push(this);if(this.method==='POST')window.posts.push(JSON.parse(body));}};
            }''', [slots, profiles, mode])
            screen = page.locator('#loadingScreen')
            def blocked(title):
                expect(screen).to_be_visible(); expect(page.locator('#workspace')).to_be_hidden(); expect(page.locator('#appHeader')).to_be_hidden()
                expect(page.locator('#loadingTitle')).to_contain_text(title)
            def respond(url, status, expr):
                page.wait_for_function('(url)=>window.requests.some(x=>x.url===url)', arg=url)
                page.evaluate(f'window.respond({url!r},{status},{expr})')
            def state(job, status=200):
                import json
                respond('/api/state', status, 'window.snapshot('+json.dumps(job)+')')
            blocked('Starting AMS-Touch')
            page.add_script_tag(content=(STATIC/'mode.js').read_text()); page.add_script_tag(content=(STATIC/'app.js').read_text())
            blocked('Starting AMS-Touch')
            respond('/api/state', 503, "{error:'Offline'}")
            blocked('unavailable'); expect(page.locator('#loadingRetry')).to_be_visible(); page.locator('#loadingRetry').click()
            state({'state':'idle','message':'Ready'}); blocked('Loading filament catalog')
            respond('/api/catalog', 503, "{error:'Offline'}")
            blocked('unavailable'); page.locator('#loadingRetry').click()
            state({'state':'idle','message':'Ready'}); respond('/api/catalog', 200, 'window.profiles')
            expect(screen).to_be_hidden(); expect(page.locator('#read')).to_be_enabled(); expect(page.locator('#idleConfirm')).to_have_count(0)
            state({'state':'idle','startup':'waiting','message':'Waiting for verified idle.'})
            blocked('AMS-Touch is starting up'); expect(page.locator('#loadingContinue')).to_be_visible()
            expect(page.locator('#loadingStartupIntro')).to_contain_text('container has just started')
            page.locator('#loadingContinue').click(); expect(screen).to_be_hidden()
            state({'state':'running','action':'read','startup':'reading','message':'Reading Slot 2...','step':2,'total':4})
            blocked('AMS-Touch is starting up'); expect(page.locator('#loadingContinue')).to_be_hidden()
            expect(page.locator('#loadingStage')).to_have_text('Stage 2 of 4')
            state({'state':'done','action':'read','message':'All four slots read.'})
            expect(screen).to_be_hidden()
            expect(page.locator('#catalogStatus')).to_contain_text('Next due')
            page.evaluate('window.due=true')
            state({'state':'idle','message':'Ready'})
            expect(page.locator('#catalogStatus')).to_contain_text('confirm printer idle')
            expect(page.locator('#refresh')).to_have_text('Refresh catalog (due)')
            assert page.evaluate('window.posts') == [] # due never starts a GUI operation
            page.evaluate('window.due=false')
            state({'state':'idle','message':'Ready'})
            expect(page.locator('#refresh')).to_have_text('Refresh catalog')
            page.evaluate('window.nextSync=null')
            state({'state':'idle','message':'Ready'})
            expect(page.locator('#catalogStatus')).to_contain_text('manual refresh only')
            expect(page.locator('#catalogStatus')).not_to_contain_text('Next due')
            expect(page.locator('#refresh')).to_be_enabled(); expect(page.locator('#idleConfirm')).to_have_count(0)
            assert page.evaluate('window.posts') == []
            # An already pending poll must not unlock the screen with stale idle state.
            page.wait_for_function("window.requests.some(x=>x.url==='/api/state')")
            page.locator('#read').click(); page.locator('#manualProceed').click(); blocked('Reading AMS')
            respond('/api/operation', 202, '{accepted:true}')
            state({'state':'idle','message':'Stale poll'}); blocked('Reading AMS')
            state({'state':'running','action':'read','message':'Reading Slot 2…','step':2,'total':4}); blocked('Reading AMS')
            expect(page.locator('#loadingStage')).to_have_text('Stage 2 of 4')
            state({'state':'done','action':'read','message':'All four slots read.'}); expect(screen).to_be_hidden(); expect(page.locator('.slot')).to_have_count(4)
            page.locator('#refresh').click(); page.locator('#manualProceed').click(); blocked('Refreshing filament catalog'); respond('/api/operation',202,'{accepted:true}')
            state({'state':'running','action':'refresh','message':'Catalog refreshed. Reading Slot 1...','step':1,'total':4}); blocked('Reading AMS')
            state({'state':'error','action':'refresh','message':'Catalog refresh failed. Retry.'}); expect(screen).to_be_hidden(); expect(page.locator('#status')).to_contain_text('failed'); expect(page.locator('#refresh')).to_be_enabled(); expect(page.locator('#idleConfirm')).to_have_count(0)
            # A lost POST response cannot cause a second write, or allow editing until a fresh read.
            page.locator('.slot').first.click();page.locator('#tabReview').click()
            page.locator('#applyManual').click(); blocked('Applying filament settings')
            respond('/api/operation', 503, "{error:'Connection error'}")
            blocked('unavailable'); state({'state':'idle','message':'Ready'}); expect(screen).to_be_hidden()
            expect(page.locator('.slot')).to_have_count(0); expect(page.locator('#status')).to_contain_text('do not resend blindly')
            page.locator('#read').click(); page.locator('#manualProceed').click(); respond('/api/operation',202,'{accepted:true}')
            state({'state':'done','action':'read','message':'Read complete'}); expect(screen).to_be_hidden();expect(page.locator('.slot')).to_have_count(4)
            assert [p['action'] for p in page.evaluate('window.posts')]==['read','refresh','assign','read']
            assert not errors,errors
            page.close();print(mode,width,height,'startup, recovery, read, refresh and ambiguous POST passed')
        browser.close()

if __name__=='__main__':main()
