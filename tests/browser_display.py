"""Optional offline layout smoke test, using real Chromium and mock API responses."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from browser_navigation import slots, profiles

STATIC=Path('ams_touch/static')
brands=['Bambu Lab','Generic','Polymaker','Overture','eSUN','INLAND','JAYO','SUNLU','Unknown']
profiles=profiles+[{'manufacturer':brand,'profile':brand+' PLA Basic','color':None,'source':'needs-color'} for brand in brands if brand!='INLAND']
profiles += [{'manufacturer':'INLAND','profile':'INLAND PLA Sample '+str(i),'color':None,'source':'needs-color'} for i in range(30)]

def main():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        for width,height,mode in [(1024,600,'lite'),(1024,500,'lite'),(1024,600,'enhanced'),(1200,600,'enhanced'),(1440,900,'enhanced'),(390,750,'lite')]:
            page=browser.new_page(viewport={'width':width,'height':height})
            page.set_default_timeout(3000)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            html=(STATIC/'index.html').read_text().replace('<link rel="stylesheet" href="/app.css">','<style>'+ (STATIC/'app.css').read_text()+'</style>').replace('<script src="/mode.js"></script><script src="/app.js"></script>','')
            page.set_content(html)
            page.evaluate('''([slots,profiles,mode])=>{const store={'ams-touch-view':mode};Object.defineProperty(window,'localStorage',{value:{getItem:k=>store[k],setItem:(k,v)=>store[k]=v}});window.XMLHttpRequest=class{open(m,u){this.url=u;}setRequestHeader(){}send(){this.status=200;this.readyState=4;this.responseText=JSON.stringify(this.url==='/api/catalog'?profiles:{slots,job:{state:'idle',message:'Ready'},catalog:{last_sync:'2026-12-14T14:48:09Z',due:false},csrf:'test',printer:{admission:'manual',status:'stale',last_read_at:'2026-12-14T14:48:09Z'}});this.onreadystatechange();}};}''',[slots,profiles,mode])
            if mode=='enhanced':page.add_style_tag(content=(STATIC/'enhanced.css').read_text())
            # Avoid network request for optional enhanced CSS in offline test.
            page.evaluate('''()=>{const add=document.head.appendChild.bind(document.head);document.head.appendChild=e=>e.tagName==='LINK'?e:add(e);}''')
            page.add_script_tag(content=(STATIC/'mode.js').read_text());page.add_script_tag(content=(STATIC/'app.js').read_text())
            assert page.locator('body').get_attribute('class')=='view-'+mode
            page.locator('#displayLayout').select_option('compact')
            assert 'layout-compact' in page.locator('body').get_attribute('class')
            nav=page.locator('.commandbar').bounding_box()
            content=page.locator('.workspaceContent').bounding_box()
            printer=page.locator('#printerPanel').bounding_box()
            assert page.locator('.commandbar #printerPanel').is_visible()
            assert page.locator('.dashboard #printerPanel').count()==0
            assert printer['x']>=nav['x'] and printer['x']+printer['width']<=nav['x']+nav['width']+1
            if width>=800:
                assert printer['y']>=page.locator('.toolbar').bounding_box()['y']+page.locator('.toolbar').bounding_box()['height']
                assert nav['y']+nav['height']-(printer['y']+printer['height'])<=15
            if width>=800:
                assert nav['x']+nav['width']<=content['x']
                read=page.locator('#read').bounding_box()
                refresh=page.locator('#refresh').bounding_box()
                assert read['y']+read['height']<=refresh['y']
                assert read['height']>=44 and refresh['height']>=44
            else:
                assert nav['y']+nav['height']<=content['y']+1
            page.locator('.slot').first.click();assert page.locator('#brandChoices button').count()==10;assert page.locator('#brandChoices button').first.get_attribute('aria-label')=='Frequently Used'
            if width>=700:
                assert page.locator('.dashboard').bounding_box()['x']<page.locator('#editor').bounding_box()['x']
                assert page.evaluate('document.documentElement.scrollHeight <= innerHeight+1')
                assert page.locator('.slot').last.bounding_box()['y']+page.locator('.slot').last.bounding_box()['height']<=height
            if width==1024 and height==600 and mode=='lite':
                page.locator('#nextColor').scroll_into_view_if_needed();end=page.locator('#nextColor').bounding_box(); editor=page.locator('#editor').bounding_box()
                assert end['y']+end['height'] <= editor['y']+editor['height']+1
            page.locator('#brandChoices button').filter(has_text='INLAND').click()
            page.locator('#materialChoices button').filter(has_text='PLA').first.click();page.get_by_role('button',name='INLAND PLA Gold',exact=True).click();assert page.locator('#paneReview').is_visible()
            assert page.locator('#apply').is_hidden();assert page.locator('#applyManual').is_enabled()
            page.locator('#displayLayout').select_option('standard');assert page.locator('#paneReview').is_visible();assert 'layout-compact' not in page.locator('body').get_attribute('class')
            assert not errors,errors
            print(mode,width,height,'compact layout, slot list, navigation and review passed');page.close()
        browser.close()
if __name__=='__main__':main()
