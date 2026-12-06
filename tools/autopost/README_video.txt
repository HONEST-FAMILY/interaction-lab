rec_smooth — deterministic, frame-stepped website interaction videos
=====================================================================

Why: real-time capture of headless Chrome (CDP screencast, Playwright recordVideo) drops and repeats
frames. rec_smooth.py never records in real time. It owns the page clock and renders one frame per step:

  per frame k (T = (k + 0.5) * 1000/fps virtual ms):
    1. send this frame's pointer input (CDP Input.dispatchMouseEvent / dispatchTouchEvent)
    2. window.scrollTo(planned y, rounded to the device-pixel grid)
    3. wait 2 native frames + 1 task  -> rAF-aligned input, scroll events, IntersectionObserver callbacks land
    4. advance virtual time to T: due setTimeout/setInterval (in order), then exactly ONE batch of
       requestAnimationFrame callbacks with timestamp T, then every CSS transition / CSS animation /
       Web Animation gets currentTime = (T - its start)   [document timeline is frozen with
       CDP Animation.setPlaybackRate(0) before navigation, so nothing advances on the wall clock]
    5. Page.captureScreenshot (PNG, device pixels) -> frames/f_00000.png

  Date, performance.now, setTimeout/Interval, requestAnimationFrame, requestIdleCallback and Math.random
  (seeded) are replaced by an init script before any page script runs. Scroll-driven animations
  (animation-timeline: scroll()) are left alone. Playwright's page.clock is NOT used: it fires rAF on a
  16 ms grid (62.5 Hz), which beats against 60/30 fps video and makes rAF-driven canvas code stutter.
  The first warm-up tick is half a 60 Hz step (phase_ms 8.33) so fixed-step accumulators (acc += dt*60) sit mid-phase and
  always run the same number of physics steps per video frame.

  Pages are prepared first: networkidle, optional pre-scroll through the page + reload (warm cache),
  native lazy images switched to eager, every <img> loaded and decode()d, document.fonts.ready.
  If any image is broken or the plan's ready_js is not truthy, the page is reloaded (load_retries) and
  the run aborts instead of recording a half-loaded page (the host had intermittent TLS errors on 11/16).
  A soft white ring (pointer indicator, 28 px) is injected and follows the pointer while an interaction
  is happening; it shrinks while pressed and fades out when the pointer leaves.

Requirements: Python 3.12, playwright (python), numpy, Pillow, installed Chrome, ffmpeg/ffprobe
(C:/Users/ssa41/bin or PATH, or env FFMPEG). On this PC every browser run MUST go through the shared
queue: python C:/project/interaction-lab/tools/web/one.py <command ...>   (never launch Chrome directly).
Run steps one after another (no parallel jobs).

Reproduce the maek2 videos (from C:/project/_issue2009/v6)
---------------------------------------------------------
  set T=C:/project/_issue2009/v6/tools   W=C:/project/_issue2009/v6/work   V=C:/project/_issue2009/v6/video

  1) record (frames + timeline.json)
     python C:/project/interaction-lab/tools/web/one.py python -I %T%/rec_smooth.py %T%/plan_maek2_hero.json --out %W%/hero
     python C:/project/interaction-lab/tools/web/one.py python -I %T%/rec_smooth.py %T%/plan_maek2_reel.json --out %W%/reel

  2) smoothness proof (frames and the delivered mp4)
     python -I %T%/smooth_check.py --timeline %W%/hero/timeline.json --frames %W%/hero/frames --video %V%/maek2_hero_1080p60.mp4 --top 90 --out %W%/hero_check.json
     python -I %T%/smooth_check.py --timeline %W%/reel/timeline.json --frames %W%/reel/frames --video %V%/maek2_reel_1080x1920.mp4 --top 70 --bottom 64 --out %W%/reel_check.json

  3) encode
     python -I %T%/encode.py hero  --frames %W%/hero/frames --fps 60 --timeline %W%/hero/timeline.json --out %V%/maek2_hero_1080p60.mp4 --max-mb 12 --crf 22 --poster %V%/maek2_hero_poster.jpg --poster-frame <frame index or mark name> --poster-max-kb 250
     python -I %T%/encode.py thumb --frames %W%/hero/frames --src-fps 60 --fps 30 --start 0 --dur 6.2 --xfade 0.5 --size 960x540 --out %V%/maek2_thumb_loop.mp4 --max-kb 900 --poster %V%/maek2_thumb_poster.jpg --poster-max-kb 120 --work %W%
     python -I %T%/encode.py reel  --frames %W%/reel/frames --fps 30 --timeline %W%/reel/timeline.json --out %V%/maek2_reel_1080x1920.mp4 --max-mb 40 --crf 17 --cover %V%/maek2_reel_cover.jpg --cover-frame <index>
     python -I %T%/encode.py sheet --video %V%/maek2_hero_1080p60.mp4 --out %V%/sheet_hero.jpg --cols 4 --rows 6 --cell-w 480 --work %W%
     python -I %T%/encode.py sheet --video %V%/maek2_reel_1080x1920.mp4 --out %V%/sheet_reel.jpg --cols 6 --rows 4 --cell-w 270 --work %W%

  encode settings: libx264 High, yuv420p (BT.709, limited range, tagged), +faststart, GOP 2 s,
  CRF searched downward/upward until the file fits the size cap; hero/thumb have no audio, the reel gets
  a silent 48 kHz stereo AAC track of exactly the video length. Thumb loop = every 2nd 60 fps frame,
  2x box-downscaled, last 0.5 s cross-faded (smoothstep) into frame 0 so the loop point is invisible.

Plan file (JSON) for a new site
-------------------------------
  {
    "name": "site_hero", "url": "https://.../index.html",
    "viewport": [1920, 1080], "dpr": 1, "mobile": false, "fps": 60,
    "pointer": "mouse" | "touch",            (default: touch when mobile)
    "hide_css": "selector{display:none!important}",   (injected after load; scroll-behavior is forced to auto)
    "prescroll": true, "eager_images": true, "seed": 7, "phase_ms": 8.33,
    "ready_js": "JS that must be truthy before recording (e.g. app booted)", "load_retries": 4,
    "log_js": "optional JS expression logged per recorded frame (e.g. app state)",
    "block_urls": ["hf-feedback"],                     (requests whose URL contains one of these are aborted)
    "swap_files": {"/img/hero.webp": "C:/.../blur/hero.webp"},   (requests whose URL contains the key get the local file)
    "indicator": {"size": 28, "pressed_scale": 0.82, "fade": 0.18},
    "steps": [ ... ]
  }
  timeline.json meta "routes" = how many requests were blocked / swapped (0 swapped = the keys did not match).
  steps (s = seconds; frames = round(s * fps); positions are CSS px of the viewport, or fractions
  of an element's box when "space" is a selector):
    {"do":"warmup","s":3}                       advance virtual time without recording (page settles)
    {"do":"hold","s":0.8}                       record, nothing driven
    {"do":"scroll_to","y":1200 | "selector":"#id","align":"top|center|bottom","offset":-40,"s":1.6,"easing":"smoothstep"}
    {"do":"scroll_by","dy":600,"s":1.0,"easing":"trap:0.3"}
    {"do":"move","space":"#stage","from":[u,v],"to":[u,v],"s":0.3}        pointer appears/moves (indicator on)
    {"do":"drag","space":"#stage","path":[[u,v],...],"s":2.4,"timing":"segments|arc","easing":"sine","press":true,"release":true}
          segments = each leg eased (natural turn-arounds), length-proportional time; arc = Catmull-Rom, constant speed
    {"do":"down"} {"do":"up"}                   press / release where the pointer is
    {"do":"tap","selector":".btn" | "at":[x,y],"approach":0.15,"press":0.1,"after":0.25}
    {"do":"leave","s":0.25}                     mouse leaves the window, indicator fades out
    {"do":"hide","s":0.25}                      indicator fades out (pointer stays)
    {"do":"eval","js":"..."}                    run JS before this frame's tick
    {"do":"mark","name":"revealed"}             name the next recorded frame (usable as --poster-frame)
  easings: linear, smoothstep, smootherstep, sine, cubic, in, out, trap:<ramp 0..0.5> (constant-speed middle)

  Tips: find the site's smooth-scroll library first (Lenis/GSAP/locomotive). If one is present, drive it
  through its own API with immediate jumps (e.g. lenis.scrollTo(y,{immediate:true}) via an "eval" step or
  hide_css) so each frame lands on the planned position; rec_smooth's virtual rAF already steps its loop.
  Keep 60 fps scroll speed under ~25 px/frame and 30 fps under ~45 device px/frame for a calm look.
  Check timeline.json "pointer_on_time" (input delivered before the tick) and run smooth_check.py.

Tour videos — one continuous glide, every slide shown (#2494, use this for new videos)
------------------------------------------------------------------------------------
  Why: the webfitter case films (webfitter.co.kr/works/dongsungbio) are recorded slowly (50 s, 24 fps) and the
  case page plays them with video.playbackRate = 3, so the viewer sees the whole page in ~17 s: one constant-speed
  scroll from the top to the footer, short waits only where a slider is turning, every slide and step shown.
  Our old plans ("scroll_to smoothstep 1.4-1.8 s, hold 0.8-1.4 s" per section) were still frames for 40-87 % of
  the video, stopped on half-empty screens and left sliders after one turn. A tour plan bakes the same idea into
  a normal 60 fps file (blog, Naver, Instagram cannot set playbackRate):

  plan keys
    "speed": 3                 page clock runs 3x the video clock (timers, rAF, CSS/Web animations). Each video
                               frame runs speed*1000/fps ms of page time as several ticks of "tick_ms" (16.67), so
                               rAF loops that clamp dt (dt = min(dt, 1/30)) still advance at the right pace.
                               At 1x a frame is one tick as before (old plans record the same frames) unless
                               the plan sets "tick_ms". Warmup always runs at 1x. A step can carry its own "speed"; changes ramp over
                               "speed_ramp" s (0.3). {"do":"speed","to":3,"ramp":0.4} changes it between steps.
    "boost": 3, "boost_still": 0.35
                               while gliding, if the picture has not changed for 4 frames (pinned/sticky section
                               whose content is already settled, long empty band) the glide speeds up to 3x
                               and drops back as soon as something moves. "boost": 1 turns it off.
    "io_assist": true          on by default when the plan has a tour step (off for other plans, so they record
                               the same frames). Chrome's IntersectionObserver never reports a target that is hidden
                               by its own clip-path (photo wipes such as clip-path: inset(0 100% 0 0) on the observed
                               box) — pages like maekjeok/2 then show those photos only after scrolling stops (their
                               scroll-idle fallback), so a continuous glide passes them as blank boxes. With io_assist
                               the recorder gives the page's observer callback the "entered" entry itself in the
                               frame the box crosses the observer's threshold and rootMargin (once per target, only
                               while it is clipped and the browser has not reported it). timeline.json frames carry
                               "io": n when that happened.
  steps
    {"do":"tour","to":{"before":"footer"} | "end" | y,"px_s":1250,"ramp":0.5,"end_hold":0.6,"stops":[...]}
        one glide from here to the end at px_s CSS px per video second with soft (half-cosine) starts/stops.
        It stops only at "stops". Stop and end positions are re-measured every frame (aim), so sections that
        move while you scroll (sticky heroes that push the next section) are still centred when it stops.
        stop: {"selector":".slider","align":"center","watch":"slides"|"hold"|"hscroll", ...options of that step,
               "steps":[ ...any steps (tap, drag, hold) run at the stop ]}
    {"do":"slides","selector":".hero-frame","slides":".hero-slide","min_s":0.8,"max_s":8,"settle":0.35,
        "drive":"auto","every":1.4}
        records until every slide (unique by image/text, clones ignored) has been at least 60 % visible on top,
        then waits "settle" s of no motion. If nothing moved for "every" s it presses next (Swiper/Slick/Flickity
        API, a next button, or the next dot/tab) — so sliders without autoplay are shown too.
        Without "slides" the slide elements are guessed (known slider classes, else same-width children).
    {"do":"hscroll","selector":".row","to":"end","px_s":860}     native horizontal scroller (overflow-x) to its end
    {"do":"scroll_to","selector":"#id","align":"center","px_s":1250}   single glide by speed instead of "s"

  draft a plan:  python -I tour_plan.py <url> --out plan.json [--viewport 1920x1080 | --mobile --viewport 390x844
                 --dpr 3] [--speed 3] [--before footer]
        scans the page (slider roots and slide selectors, overflow-x rails, footer/contact/visit) and writes a
        tour plan: hero slider first, one tour with a stop per slider/rail, ending above the footer/contact.
        Add taps for click-only features (date picking, room options, tabs) as "steps" of a stop, hide_css for
        showroom notes, swap_files for faces, then record.

  good numbers (1920x1080, 60 fps): speed 3, px_s 1150-1300 (= 1.1-1.2 screen heights per second, ~21 px/frame),
  ramp 0.5, slides every 0.8-1.6, end above the footer/contact. Length comes out 15-30 s for a whole page.
  Example: plan_sosol_tour.json (pension-1: 3 hero photos, room card rail, room option tap, two dates tapped).
  Example: plan_maek2_tour.json (maekjeok/2: mural rub at 1x with the pointer, then "speed" 3 and one glide to
           just above #visit; its log_js 4th value counts clip-hidden photos still hidden in view — keep it 0).
  Check the contact sheet for blank boxes where a photo should be (see io_assist) before publishing.

Children's faces and customer contacts (portfolio videos are public)
-------------------------------------------------------------------
  Blur at the image source, not on the video: download the site's photos, blur the faces, and let the
  recorder serve the blurred files through "swap_files". Every scroll position then shows blurred faces.
    1) model (once): https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
       needs opencv-python >= 4.8 (cv2.FaceDetectorYN)
    2) python -I face_blur.py <yunet.onnx> <orig_dir> <blur_dir> <check_sheet.jpg> [extra_faces.json]
       detects at 1x/2x/3x, blurs an ellipse 45 % larger than each face, keeps format and transparency,
       writes <blur_dir>/_faces.json and a sheet with red boxes. Look at the sheet: side faces, faces behind
       hands and small faces in group photos are missed; add them by hand in extra_faces.json
       {"card.jpg": [[x1, y1, x2, y2]]} and run again.
    3) plan "swap_files": {"/img/<name>": "<blur_dir>/<name>"} for every photo with a person.
  Phone numbers, e-mails and addresses in the header: hide_css with filter:blur(6px) on that element.
  Do not film the footer or the contact section. Feedback widgets of preview hosts: "block_urls".
  Example: plan_dr2_hero.json (dancingrainbow draft 2, 22 s, 11 photos swapped, header phone blurred).

Outputs of rec_smooth.py: <out>/frames/f_%05d.png, <out>/timeline.json (per frame: virtual time,
planned/actual scrollY, pointer, timers/rAF/animation counts, log_js value; segments; marks).
Frame folders are large (1080p PNG ~1.7 MB each): delete them after encoding if over 2 GB.
