"""Offline Chromium test of setup gating, retry and existing catalog."""
from pathlib import Path
from playwright.sync_api import sync_playwright
from browser_navigation import slots, profiles
STATIC=Path('ams_touch/static')

def main():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        for width,height,existing in [(1024,600,False),(390,750,False),(1440,900,True)]:
            page=browser.new_page(viewport={'width':width,'height':height});page.set_default_timeout(6000)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            html=(STATIC/'index.html').read_text().replace('<link rel="stylesheet" href="/app.css">','<style>'+ (STATIC/'app.css').read_text()+'</style>').replace('<script src="/mode.js"></script><script src="/app.js"></script>','')
            page.set_content(html)
            page.evaluate('''([slots,profiles,existing])=>{const store={'ams-touch-view':'lite'};Object.defineProperty(window,'localStorage',{value:{getItem:k=>store[k],setItem:(k,v)=>store[k]=v}});window.posts=[];window.catalogAvailable=existing;window.slotData=existing?slots:[];window.mockSlots=slots;window.job={state:'idle',message:'Ready'};window.XMLHttpRequest=class{open(m,u){this.url=u;this.method=m;}setRequestHeader(){}send(body){let response;if(this.method==='POST'){window.posts.push(JSON.parse(body));window.job={state:'running',action:'refresh',message:'Scanning',initial_setup:!window.catalogAvailable,step:1,total:2};response={accepted:true};this.status=202;}else{this.status=200;response=this.url==='/api/catalog'?(window.catalogAvailable?profiles:[]):{slots:window.slotData,job:window.job,catalog:{last_sync:window.catalogAvailable?'2026-12-14T14:48:09Z':null,due:!window.catalogAvailable},csrf:'test'};}this.readyState=4;this.responseText=JSON.stringify(response);this.onreadystatechange();}};}''',[slots,profiles,existing])
            page.add_script_tag(content=(STATIC/'mode.js').read_text());page.add_script_tag(content=(STATIC/'app.js').read_text())
            if not existing:
                if width==1024: page.locator('#displayLayout').select_option('compact')
                assert page.locator('#setup').is_visible() and page.locator('#workarea').is_hidden()
                assert page.locator('#read').is_disabled() and page.locator('#refresh').is_disabled() and page.locator('#setupRefresh').is_disabled()
                page.locator('#setupConfirm').check();page.locator('#setupRefresh').click();assert page.locator('#setupRefresh').is_disabled()
                page.evaluate("window.job={state:'error',action:'refresh',message:'Catalog refresh failed. Retry.'}")
                page.wait_for_function("document.getElementById('setupHint').textContent.includes('Retry')")
                assert page.locator('#read').is_disabled() and page.locator('#setupRefresh').is_disabled()
                page.locator('#setupConfirm').check();page.locator('#setupRefresh').click()
                page.evaluate("window.catalogAvailable=true;window.job={state:'running',action:'refresh',initial_setup:true,message:'Catalog refreshed. Reading A1...',step:1,total:4}")
                page.wait_for_function("document.getElementById('setupHint').textContent.includes('Reading A1')")
                assert page.locator('#loadingScreen').is_visible() and page.locator('#setup').is_hidden() and page.locator('#workarea').is_hidden()
                assert 'Reading AMS' in page.locator('#loadingTitle').inner_text()
                assert page.locator('#read').is_disabled() and page.locator('#setupRefresh').is_disabled()
                if width==390:
                    page.evaluate("window.job={state:'error',action:'refresh',message:'Catalog saved, but AMS read failed. Tap Read AMS to retry.'}")
                    page.locator('#workarea').wait_for(state='visible')
                    assert page.locator('.slot').count()==0 and page.locator('#read').is_disabled()
                    assert page.locator('#idleConfirm').is_enabled()
                    assert 'Catalog saved' in page.locator('#status').inner_text()
                else:
                    page.evaluate("window.slotData=window.mockSlots;window.job={state:'done',action:'refresh',message:'Catalog refreshed and all four AMS slots read.'}")
                    page.locator('#setup').wait_for(state='hidden');page.locator('#workarea').wait_for(state='visible')
                    assert page.locator('.slot').count()==4
                assert page.evaluate('window.posts')==[{'action':'refresh','confirmed':True}]*2
            else:
                assert page.locator('#setup').is_hidden() and page.locator('#workarea').is_visible()
                assert page.evaluate('window.posts')==[]
            assert page.locator('#read').is_disabled() and page.locator('#refresh').is_disabled()
            page.locator('#idleConfirm').check()
            assert page.locator('#read').is_enabled() and page.locator('#refresh').is_enabled()
            assert not errors,errors
            page.close();print(width,height,'existing catalog bypass' if existing else 'setup gating, automatic pull and retry path passed')
        browser.close()
if __name__=='__main__':main()
