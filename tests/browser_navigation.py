"""Optional Chromium browser smoke test; no printer or live server required."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

STATIC = Path('ams_touch/static')
slots=[{'slot':'A'+str(i),'profile':'INLAND '+p,'color':c+'FF','similarity':.99} for i,(p,c) in enumerate([('PLA White','#FFFFFF'),('PLA Rainbow','#F330F9'),('PLA True Green','#057748'),('PLA Gold','#FFD700')],1)]
profiles=[{'manufacturer':'INLAND','profile':s['profile'],'color':s['color'][:7],'source':'profile-name'} for s in slots]

def main():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        for ua,width,mode in [('Mozilla/5.0 (X11; Linux x86_64) Chrome/130.0.0.0',1440,'enhanced'),('Mozilla/5.0 (X11; Linux armv7l) Chrome/90.0.0.0',800,'lite'),('Mozilla/5.0 (Android; Mobile) Chrome/90.0.0.0',390,'lite')]:
            page=browser.new_page(viewport={'width':width,'height':800},user_agent=ua)
            posts=[]; errors=[]; assets=[]
            def handle(route):
                path=route.request.url.split('ams-touch.test',1)[-1];assets.append(path)
                if path=='/api/state': route.fulfill(json={'slots':slots,'job':{'state':'idle','message':'Ready'},'catalog':{'last_sync':'2026-12-14T14:48:09Z','due':False},'csrf':'test'})
                elif path=='/api/catalog': route.fulfill(json=profiles)
                elif path=='/api/operation': posts.append(route.request.post_data_json);route.fulfill(status=202,json={'accepted':True})
                elif path in ('/','/app.js','/app.css','/mode.js','/enhanced.css'):
                    f=STATIC/('index.html' if path=='/' else path[1:]);route.fulfill(body=f.read_bytes(),content_type={'.html':'text/html','.js':'application/javascript','.css':'text/css'}[f.suffix])
                else: route.fulfill(status=404,body='')
            page.route('http://ams-touch.test/**',handle);page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto('http://ams-touch.test/');page.locator('.slot').first.wait_for();page.wait_for_timeout(200)
            assert page.locator('body').get_attribute('class')=='view-'+mode
            assert ('/enhanced.css' in assets)==(mode=='enhanced')
            page.locator('.slot').first.click();assert page.locator('#paneMaterial').is_visible();assert page.locator('.activeSlot').count()==1
            if width>=540: assert page.locator('.dashboard').bounding_box()['x']<page.locator('#editor').bounding_box()['x']
            assert page.locator('#hex').input_value()=='#FFFFFF'
            page.get_by_role('button',name='Frequently Used',exact=True).click();assert page.locator('#frequentEmpty').is_visible();page.locator('#backFrequent').click();page.locator('#brandChoices .brandChoice').filter(has_text='INLAND').first.click();page.locator('#materialChoices button').filter(has_text='PLA').first.click();page.get_by_role('button',name='INLAND PLA Gold',exact=True).click();assert page.locator('#paneReview').is_visible();assert page.locator('#hex').input_value()=='#FFD700'
            page.locator('#adjustReviewColor').click();page.get_by_role('button',name='Brown',exact=True).click();assert page.locator('#hex').input_value()=='#8B4513'
            page.locator('#nextReview').click();assert page.locator('#paneReview').is_visible();assert page.locator('#applyManual').is_enabled();assert page.locator('#reviewProfile').inner_text()=='INLAND PLA Gold'
            assert page.locator('#applyManual').is_enabled();assert page.locator('#confirm').count()==0
            page.locator('#tabColor').click();page.locator('#auto').click();page.locator('#nextReview').click();assert page.locator('#applyManual').is_enabled()
            page.locator('#applyManual').click();page.wait_for_timeout(100);assert len(posts)==1 and posts[0]['profile']=='INLAND PLA Gold' and posts[0]['color']=='#FFD700' and posts[0]['expected']['profile']=='INLAND PLA White'
            assert not errors,errors;page.close();print(mode,width,'navigation and guarded assignment passed')
        browser.close()
if __name__=='__main__': main()
