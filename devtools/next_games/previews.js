// External references for local scouting only. Keep keys aligned with plan titles.
const previews = {
  "SuperTuxKart": {
    "source": "https://commons.wikimedia.org/wiki/File%3ASuperTuxKart_in-race_%282018%29.png",
    "image": "https://upload.wikimedia.org/wikipedia/commons/6/64/SuperTuxKart_in-race_%282018%29.png"
  },
  "FlightGear": {
    "source": "https://fr.flightgear.org/forums/viewtopic.php?id=2204",
    "image": "https://i40.servimg.com/u/f40/16/10/37/58/captu399.jpg"
  },
  "StarCraft II": {
    "source": "https://gamek.vn/vi-sao-rong-ra-7-nam-troi-cuoi-cung-starcraft-2-lai-chiu-cho-choi-mien-phi-201711062310088.chn",
    "image": "https://genk.mediacdn.vn/2017/photo-0-1509984345259.jpg"
  },
  "0 A.D.": {
    "source": "https://wildfiregames.com/",
    "image": "https://wildfiregames.com/img/4.jpg"
  },
  "Screeps": {
    "source": "https://store.screeps.com/",
    "image": "https://cdn.xsolla.net/merchant-bucket-prod/files/uploaded/sitebuilder/249/eb65a51a14669ac990d1fc184be8c62e.png"
  },
  "Battlesnake": {
    "source": "https://sharkpillow.com/post/battlesnake/",
    "image": "https://sharkpillow.com/images/battlesnake/battlesnake-arena_hucacf1162960c4c058a2997b12c80207a_114943_900x500_fit_box_3.png"
  },
  "Lux AI S3": {
    "source": "https://zenn.dev/kurupical/articles/61dbeedf89a29d",
    "image": "https://storage.googleapis.com/zenn-user-upload/0a65ad23884b-20250401.gif"
  },
  "Lux AI 2021": {
    "source": "https://wiki.grenc.eu/dev/challenge/lux-ai",
    "image": "https://grenc.eu/resources/wiki/lux-ai/lux-ai.gif"
  },
  "Neural MMO": {
    "source": "https://openai.com/index/neural-mmo/",
    "image": "https://images.ctfassets.net/kftzwdyauwt9/260e0a3f-c0ad-4f1a-872a3b988dd5/0108cb3658e4c62d1f102f00c3ed631b/neural-mmo.jpg"
  },
  "OpenTTD": {
    "source": "https://flathub.org/en/apps/org.openttd.OpenTTD",
    "image": "https://imgproxy.flathub.org/insecure/dpr%3A1/f%3Awebp/rs%3Afill-down/aHR0cHM6Ly9kbC5mbGF0aHViLm9yZy9tZWRpYS9vcmcvb3BlbnR0ZC9PcGVuVFREL2Q2MzFkMDMyNjc4ZTc2YmJkZmNjYjVkNGZjMTc1MzIzL3NjcmVlbnNob3RzL2ltYWdlLTNfb3JpZy5wbmc"
  },
  "Battle for Wesnoth": {
    "source": "https://flathub.org/en/apps/org.wesnoth.Wesnoth",
    "image": "https://imgproxy.flathub.org/insecure/dpr%3A1/f%3Awebp/rs%3Afill-down/aHR0cHM6Ly9kbC5mbGF0aHViLm9yZy9tZWRpYS9vcmcvd2Vzbm90aC9XZXNub3RoLzIzOGVlNDNkYjMwZDNjYTcwMTEyYzM0YjQ0MTZiZGY0L3NjcmVlbnNob3RzL2ltYWdlLTVfb3JpZy5wbmc"
  },
  "ConnectX": {
    "source": "https://plays.org/play-connect-four/",
    "image": "https://plays.org/screenshots/play-connect-four-game-play.png"
  },
  "Hungry Geese": {
    "source": "https://engineering.dena.com/blog/2021/12/distributed-reinforcement-learning-with-handyrl/",
    "image": "https://engineering.dena.com/blog/2021/12/distributed-reinforcement-learning-with-handyrl/image_7.png"
  },
  "Planet Wars": {
    "source": "https://dracoater.blogspot.com/2010/09/google-ai-challenge.html",
    "image": "https://1.bp.blogspot.com/_13GxZrI8up4/TJx9pOjzPuI/AAAAAAAAC_A/LtR9Xi00h3E/s640/PlanetWars.png"
  },
  "Rock Paper Scissors": {
    "source": "https://dev.to/luis_alejandrosolano_776/building-a-rock-paper-scissors-simulation-with-javascript-animation-logic-and-persistence-1o9o",
    "image": "https://media2.dev.to/dynamic/image/width%3D1000%2Cheight%3D420%2Cfit%3Dcover%2Cgravity%3Dauto%2Cformat%3Dauto/https%3A/dev-to-uploads.s3.amazonaws.com/uploads/articles/ohae5944sp3hpj5obusi.png"
  },
  "Luanti (Minetest)": {
    "source": "https://gb.readly.com/magazines/linux-format/2025-02-04/679ac632b7fdda690415945c?srsltid=AfmBOoq1mvwUK-ePWgSkljEE2Xz0X9NHvslzrO3DhhUXqQmWBJuIFyKt",
    "image": "https://dt565gqrz3z7y.cloudfront.net/ce/image/ZSIG0LLz1PW-CPMgxL7G1g.jpg"
  },
  "Widelands": {
    "source": "https://flathub.org/en/apps/org.widelands.Widelands",
    "image": "https://dl.flathub.org/media/org/widelands/Widelands/07688f77ee219fb3940c807cf1129876/screenshots/image-7_orig.png"
  },
  "MetaDrive": {
    "source": "https://di-engine-docs.readthedocs.io/en/latest/13_envs/metadrive.html",
    "image": "https://di-engine-docs.readthedocs.io/en/latest/_images/metadrive.gif"
  },
  "CarRacing": {
    "source": "https://blog.csdn.net/Scc_hy/article/details/135179576",
    "image": "https://i-blog.csdnimg.cn/blog_migrate/baecb444e85cf2ced0362cd6c71c10e4.gif"
  },
  "highway-env": {
    "source": "https://highway-env.farama.org/environments/highway/",
    "image": "https://highway-env.farama.org/_images/highway.gif"
  },
  "Crafter": {
    "source": "https://engineering.dena.com/blog/2023/08/llm_gameai_paper/",
    "image": "https://engineering.dena.com/blog/2023/08/llm_gameai_paper/crafter.png"
  },
  "ViZDoom (Freedoom)": {
    "source": "https://ubuntu.com/blog/can-it-play-doom-running-an-ai-lan-party-on-a-spark-cluster-with-vizdoom",
    "image": "https://res.cloudinary.com/canonical/image/fetch/f_auto%2Cq_auto%2Cfl_sanitize%2Cc_fill%2Cw_2025/https%3A%2F%2Fubuntu.com%2Fwp-content%2Fuploads%2Ffd1f%2Fvizdoom-alive.jpg"
  },
  "NetHack": {
    "source": "https://nethackwiki.com/wiki/Curses_interface",
    "image": "https://nethackwiki.com/mediawiki/images/thumb/9/96/Expanded-status.png/800px-Expanded-status.png"
  },
  "Miniworld": {
    "source": "https://bytez.com/docs/neurips/73602/paper",
    "image": "https://cdn.bytez.com/mobilePapers/v2/neurips/73602/images/1-0.png"
  },
  "Knights Archers Zombies": {
    "source": "https://pettingzoo.farama.org/environments/butterfly/knights_archers_zombies/",
    "image": "https://pettingzoo.farama.org/_images/butterfly_knights_archers_zombies.gif"
  },
  "Flare": {
    "source": "https://flathub.org/de/apps/org.flarerpg.Flare",
    "image": "https://dl.flathub.org/media/org/flarerpg/Flare/e495586f17861fb2e260743913d53ac0/screenshots/image-2_orig.png"
  },
  "SuperTux": {
    "source": "https://flathub.org/tr/apps/org.supertuxproject.SuperTux",
    "image": "https://dl.flathub.org/media/org/supertuxproject/SuperTux/4f6b0552fdc2366441e0bdc30b86f123/screenshots/image-1_orig.png"
  },
  "Veloren": {
    "source": "https://veloren.net/blog/devblog-156",
    "image": "https://s3.eu-central-2.wasabisys.com/veloren-blog/cdn/597826574095613962/934018935450398750/screenshot_1642716043656.png"
  },
  "Beyond All Reason": {
    "source": "https://www.beyondallreason.info/",
    "image": "https://assets.website-files.com/5c68622246b367adf6f3041d/5feb49d07c8d4b4a73c3e6a7_BAR_scale-realism2web.jpg"
  },
  "Xonotic": {
    "source": "https://commons.wikimedia.org/wiki/File%3AXonotic_0.8.2_rocket.jpg",
    "image": "https://upload.wikimedia.org/wikipedia/commons/4/43/Xonotic_0.8.2_rocket.jpg"
  },
  "Google Research Football": {
    "source": "https://di-engine-docs.readthedocs.io/en/latest/13_envs/gfootball.html",
    "image": "https://di-engine-docs.readthedocs.io/en/latest/_images/verify_gfootball.png"
  },
  "Pokemon Showdown (own server)": {
    "source": "https://paarthtandon.com/projects/200pokemon/",
    "image": "https://paarthtandon.com/images/pokemon.png"
  },
  "Stunt Rally 3": {
    "source": "https://www.oldergeeks.com/downloads/file.php?id=4363",
    "image": "https://www.oldergeeks.com/downloads/gallery/StuntRally5.jpg"
  },
  "Pioneer Space Sim": {
    "source": "https://pioneerspacesim.net/",
    "image": "https://pioneerspacesim.net/carousel/gas-giant.jpg"
  },
  "MuJoCo humanoid (Gymnasium)": {
    "source": "https://gymnasium.farama.org/v0.29.0/environments/mujoco/humanoid/",
    "image": "https://gymnasium.farama.org/v0.29.0/_images/humanoid.gif"
  },
  "Unity ML-Agents examples": {
    "source": "https://habr.com/ru/companies/piter/articles/507212/",
    "image": "https://habrastorage.org/webt/vb/sz/5m/vbsz5musziyq5yighwu_iq0eggu.png"
  },
  "Red Eclipse 2": {
    "source": "https://commons.wikimedia.org/wiki/File%3ARed_Eclipse_2_Screenshot_-_Edge.png",
    "image": "https://upload.wikimedia.org/wikipedia/commons/c/ce/Red_Eclipse_2_Screenshot_-_Edge.png"
  },
  "Rigs of Rods": {
    "source": "https://kanobu.ru/games/rigs-of-rods/",
    "image": "https://u.kanobu.ru/screenshots/93/5286304e-824e-438d-8087-c8fe51ac0448.jpg"
  },
  "OpenRA": {
    "source": "https://www.throneofgeeks.com/files/file/98-openra/",
    "image": "https://www.throneofgeeks.com/uploads/monthly_2022_01/openra-ss02.jpg.8b454353cf20cbb8aac5a48c30049b27.jpg"
  },
  "Techmino": {
    "source": "https://kotaku.com/games/techmino-1/gallery/1",
    "image": "https://kotaku.com/igdb/image/upload/t_original/sczjud.jpg"
  },
  "Mindustry": {
    "source": "https://applespbevent.ru/mindustry-stroitielnaia-stratieghiia-i-tower-defence-s-otkrytym-iskhodnym-kodom/",
    "image": "https://applespbevent.ru/content/images/2023/12/mindustry-1536x1151.jpg"
  },
  "Zero-K": {
    "source": "https://www.heise.de/download/product/zero-k-79729",
    "image": "https://www.heise.de/download/media/zero-k-79729/zero-k-1_1-1-16.jpg"
  },
  "Battlecode": {
    "source": "https://news.mit.edu/2023/robot-armies-battlecode-epic-screen-battles-0303",
    "image": "https://news.mit.edu/sites/default/files/images/202303/MIT-Battlecode-01-PRESS.jpg"
  },
  "Speed Dreams": {
    "source": "https://www.ossblog.org/speed-dreams/",
    "image": "https://i0.wp.com/www.ossblog.org/wp-content/uploads/2017/07/SpeedDreams.jpg?fit=800%2C450&ssl=1"
  },
  "Generals.io (bot server)": {
    "source": "https://pitchwall.co/product/generals-io",
    "image": "https://cdn1.betapage.co/images/67130218-67130349.png"
  },
  "Lichess bot": {
    "source": "https://talkchess.com/viewtopic.php?start=40&t=83594",
    "image": "https://i.ibb.co/rfJPC52/Immagine-Whats-App-2024-04-18-ore-10-28.png"
  },
  "Naev": {
    "source": "https://naev.org/media/",
    "image": "https://naev.org/imgs/screenshots_0.12.0/png/wunomi.png"
  },
  "PyFlyt drones": {
    "source": "https://taijunjet.com/PyFlyt/documentation/pz_envs/ma_quadx_hover_env.html",
    "image": "https://raw.githubusercontent.com/jjshoots/PyFlyt/master/readme_assets/quadx_hover.gif"
  },
  "gym-pybullet-drones": {
    "source": "https://hub.baai.ac.cn/view/8164",
    "image": "https://simg.baai.ac.cn/uploads/2021/05/37f2645a6e0b2e040cfb37f2af6cdca1.png"
  },
  "Unvanquished": {
    "source": "https://flathub.org/en/apps/net.unvanquished.Unvanquished",
    "image": "https://imgproxy.flathub.org/insecure/dpr%3A1/f%3Awebp/rs%3Afill-down/aHR0cHM6Ly9kbC5mbGF0aHViLm9yZy9tZWRpYS9uZXQvdW52YW5xdWlzaGVkL1VudmFucXVpc2hlZC8xNGJjYzI0ZWUyZmI4OTY1MjZkM2M5OWJkOTRkZTNmNC9zY3JlZW5zaG90cy9pbWFnZS0xX29yaWcucG5n"
  },
  "Hypersomnia": {
    "source": "https://store.steampowered.com/app/2660970/Hypersomnia/",
    "image": "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/2660970/ss_c1fbebedb46d758f061ba53b087a5ddda769a55a.1920x1080.jpg?t=1721499372"
  },
  "shapez (community edition)": {
    "source": "https://steamcommunity.com/app/1318690/",
    "image": "https://clan.akamai.steamstatic.com/images/43169810/101ed8fb528241bc82de272ab606eee6187586f0.jpg"
  },
  "Shattered Pixel Dungeon": {
    "source": "https://toucharcade.com/games/shattered-pixel-dungeon",
    "image": "https://is1-ssl.mzstatic.com/image/thumb/Purple112/v4/04/7b/eb/047bebee-6017-c62a-4948-858dc9baf0ce/01c8487b-b73f-4288-82e9-28ea06391682_mage-boss.png/552x414bb.png"
  },
  "Frogatto": {
    "source": "https://frogatto.com/screenshots/",
    "image": "https://frogatto.com/screenshot_imgs/v_1_3/frogatto_grotto.png"
  },
  "Rocket League": {
    "source": "https://www.ggrecon.com/guides/best-rocket-league-settings-pc-ps5-xbox/",
    "image": "https://www.ggrecon.com/media/d2njrzqg/rocket-league-2.jpg?format=webp"
  },
  "Dota 2": {
    "source": "https://steelseries.com/blog/pretend-to-watch-dota-29",
    "image": "https://media.steelseriescdn.com/blog/posts/how-to-watch-dota/2d17664fa119470cad33f16f9788fb69.png"
  },
  "StarCraft II real footage": {
    "source": "https://www.fxxz.com/gonglue/16122.html",
    "image": "https://pic.fxxz.com/up/2011-4/201148111454715.jpg"
  },
  "Beyond All Reason (graphics)": {
    "source": "https://www.igdb.com/games/beyond-all-reason/presskit",
    "image": "https://images.igdb.com/igdb/image/upload/t_original/sc8xwp.jpg"
  },
  "Counter-Strike 2 (offline vs bots)": {
    "source": "https://www.engadget.com/counter-strike-2-is-now-available-as-a-free-upgrade-to-csgo-204755738.html",
    "image": "https://s.yimg.com/ny/api/res/1.2/4RBEAGrG5nolNKW38tjccw--/YXBwaWQ9aGlnaGxhbmRlcjt3PTEyMDA7aD02NzU-/https%3A/s.yimg.com/os/creatr-uploaded-images/2023-09/47343f60-5d74-11ee-b345-10daab406693"
  },
  "Endless Sky": {
    "source": "https://store.steampowered.com/app/404800/Endless_Sky__High_DPI/",
    "image": "https://cdn.akamai.steamstatic.com/steam/apps/404800/ss_a7e0e6a54dec390b90816aecc5a7e17b0b655bcd.1920x1080.jpg?t=1698052949"
  },
  "TORCS": {
    "source": "https://pingvinus.ru/game/torcs",
    "image": "https://pingvinus.ru/cr_images/screenshot/637-torcs.png"
  },
  "Unciv": {
    "source": "https://steamdb.info/app/2118950/",
    "image": "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/2118950/ss_fb5661594383da02f63b5b68660a2ce9c44b2683.jpg"
  },
  "Freeciv": {
    "source": "https://www.gamestar.de/galerien/freeciv%2C93582.html",
    "image": "https://images.cgames.de/images/gamestar/279/freeciv_2239342.jpg"
  },
  "CodinGame arenas": {
    "source": "https://www.codingame.com/multiplayer/bot-programming/back-to-the-code",
    "image": "https://static.codingame.com/servlet/fileservlet?id=2302269187609"
  },
  "Oolite": {
    "source": "https://flathub.org/br/apps/space.oolite.Oolite",
    "image": "https://dl.flathub.org/media/s/sp/space.oolite.oolite/d355360faf80ff919d0b3a1861db0a09/screenshots/image-1_1248x701%401.png"
  },
  "Vega Strike": {
    "source": "https://holarse.de/wiki/Vega_Strike",
    "image": "https://holarse.de/sites/default/files/8/vegastrike-3.jpg"
  },
  "Armagetron Advanced": {
    "source": "https://itch.io/devlog/166204/armagetron-advanced-0290-released.amp",
    "image": "https://img.itch.zone/aW1hZ2UvNjgzNTYwLzM3NTkzNjIucG5n/696x512%23/TfLHq%2F.png"
  },
  "OpenArena": {
    "source": "https://flathub.org/pt-BR/apps/io.github.ec_.Quake3e.OpenArena",
    "image": "https://dl.flathub.org/media/io/github/ec_.Quake3e.OpenArena/a3560988896098449560d0a3129f3df9/screenshots/image-5_752x423%401.png"
  },
  "AssaultCube": {
    "source": "https://tuxarena.com/intro/ref_fps.php",
    "image": "https://tuxarena.com/intro/screens/ref_fps/assaultcube.png"
  },
  "Cube 2 Sauerbraten": {
    "source": "https://www.indiedb.com/games/sauerbraten-cube-2/images/new-release-in-next-couple-months5",
    "image": "https://media.indiedb.com/images/games/1/1/281/sauerbraten_2010-05-04_20-46-57-25.jpg"
  },
  "Teeworlds / DDNet": {
    "source": "https://www.pcspielekompass.de/kostenlose-shooter-vorgestellt/33-teeworlds.html",
    "image": "https://www.pcspielekompass.de/images/screenshots/teeworlds/teeworlds1.jpg"
  },
  "OpenClonk": {
    "source": "https://fossgames.com/openclonk-2d-action-open-source-version-clonk/",
    "image": "https://i0.wp.com/fossgames.com/wp-content/uploads/2015/11/OpenClonk-free-2D-action-adventure-game1.png?ssl=1"
  },
  "Dwarf Fortress Classic": {
    "source": "https://gnn.gamer.com.tw/detail.php?sn=251443",
    "image": "https://truth.bahamut.com.tw/s01/202306/0e05143630fb3906f6554b7a93771732.JPG"
  },
  "Cataclysm: DDA": {
    "source": "https://steamcommunity.com/app/2330750/screenshots/",
    "image": "https://images.steamusercontent.com/ugc/5166011161354319/99B99013AFE15E63710069A9CECEAA3AB6A1501A/?ima=fit&imcolor=%23000000&impolicy=Letterbox&imw=1024&letterbox=false"
  },
  "Godot RL Agents examples": {
    "source": "https://deepai.org/publication/godot-reinforcement-learning-agents",
    "image": "https://images.deepai.org/converted-papers/2112.03636/figures/envs2.png"
  },
  "Trackmania Nations Forever": {
    "source": "https://trackmania-nations-forever.en.softonic.com/",
    "image": "https://images.sftcdn.net/images/t_app-cover-l%2Cf_auto/p/3126ebda-96d1-11e6-8730-00163ec9f5fa/2076275519/trackmania-nations-forever-screenshot.jpg"
  },
  "CARLA": {
    "source": "https://carla.readthedocs.io/en/0.9.8/adv_rendering_options/",
    "image": "https://carla.readthedocs.io/en/0.9.8/img/epic_quality_capture.png"
  },
  "Colosseum (AirSim)": {
    "source": "https://docs.px4.io/main/en/sim_airsim/index",
    "image": "https://i.ytimg.com/vi/DiqgsWIOoW4/maxresdefault.jpg"
  },
  "Hedgewars": {
    "source": "https://hedgewars.itch.io/hedgewars",
    "image": "https://img.itch.zone/aW1hZ2UvNTAwOTU5LzI1OTE5MDQucG5n/original/SEkdCW.png"
  },
  "OGS Go bot": {
    "source": "https://forums.online-go.com/t/game-page-wider-right-column-game-chat-etc/48203",
    "image": "https://ogs-forums.s3.dualstack.us-east-1.amazonaws.com/original/3X/7/5/757e23f46e8b0a131a9540ce483463e90221e154.jpeg"
  },
  "Dungeon Crawl Stone Soup": {
    "source": "https://futurefive.co.nz/story/dungeon-crawl-stone-soup",
    "image": "https://futurefive.co.nz/uploads/story/2015/04/24/compatible_hohjotsjhwyr9b0wglus.jpg"
  },
  "Brogue CE": {
    "source": "https://flathub.org/en/apps/com.github.tmewett.BrogueCE",
    "image": "https://dl.flathub.org/media/com/github/tmewett.BrogueCE/48d448991e6c13ac7c02431fcb64ade5/screenshots/image-2_orig.png"
  },
  "Extreme Tux Racer": {
    "source": "https://www.collabora.com/news-and-blog/blog/2018/10/31/introducing-zink-opengl-implementation-vulkan/",
    "image": "https://www.collabora.com/assets/images/blog/zink/zink-etr.png"
  },
  "MegaGlest": {
    "source": "https://flathub.org/en/apps/org.megaglest.MegaGlest",
    "image": "https://dl.flathub.org/media/org/megaglest/MegaGlest/5086f171801464f637c4cae012c8c424/screenshots/image-3_orig.webp"
  },
  "Yorg": {
    "source": "https://www.indiedb.com/games/yorg/presskit",
    "image": "https://media.indiedb.com/images/presskit/1/1/632/general/yorg_0_10_b.jpg"
  },
  "Team Fortress 2 (own server)": {
    "source": "https://www.gamestar.de/artikel/beste-shooter-aller-zeiten%2C3398639%2Cseite12.html",
    "image": "https://images.cgames.de/images/gamestar/226/37-team-fortress-2_6246398.jpg"
  },
  "Warzone 2100": {
    "source": "https://gaming.hwupgrade.it/articoli/videogames/4111/retrogaming-warzone-2100-e-l-arte-della-guerra-open-source_2.html",
    "image": "https://gaming.hwupgrade.it/articoli/videogames/4111/warzone2.jpg"
  },
  "Simutrans": {
    "source": "https://linux.softpedia.com/get/GAMES-ENTERTAINMENT/Simulation/Simutrans-4037.shtml",
    "image": "https://linux-cdn.softpedia.com/screenshots/Simutrans_1.jpg"
  },
  "FreeCol": {
    "source": "https://fossgames.com/freecol-free-download-4x-strategy-pc-game/",
    "image": "https://i0.wp.com/fossgames.com/wp-content/uploads/2015/11/FreeCol-Free-Download-4X-Strategy-PC-Game.jpg"
  },
  "Grand Theft Auto V (Story Mode)": {
    "source": "https://www.versionmuseum.com/history-of/grand-theft-auto",
    "image": "https://www.versionmuseum.com/images/games/grand-theft-auto/grand-theft-auto%5E2013%5Egta-5-gameplay2.jpg"
  },
  "Genshin Impact": {
    "source": "https://www.inside-games.jp/article/2024/11/06/161153.html",
    "image": "https://s.inside-games.jp/imgs/p/XDbCbghKzVCeRs9WXItNCQoLUAcGBQQDAgEA/1513335.jpg?zoom=spacing"
  },
  "Apex Legends (watch only)": {
    "source": "https://www.twitch.tv/districtfps",
    "image": "https://static-cdn.jtvnw.net/twitch-clips-thumbnails-prod/ZealousBeautifulSnakeUnSane-rKvV5UxT8Fq2WJ8i/670eb19f-5103-4012-95a5-1aee49eeaa49/preview.jpg"
  },
  "Fortnite (watch only)": {
    "source": "https://yourgames.tv/fortnite-building-tips-to-dominate-with-confidence/",
    "image": "https://sp-ao.shortpixel.ai/client/to_auto%2Cq_lossless%2Cret_img%2Cw_696%2Ch_392/https%3A/yourgames.tv/wp-content/uploads/2023/01/Fortnite-building-tips-build-fights-squad-1024x576.jpg"
  },
  "War Thunder (replays only)": {
    "source": "https://www.ligadegamers.com/mejores-juegos-gratis-steam/",
    "image": "https://cdn.ligadegamers.com/imagenes/war-thunder-gratis-steam-cke.jpg"
  },
  "Warframe (watch only)": {
    "source": "https://www.gamepro.de/galerien/warframe%2C96149.html",
    "image": "https://images.cgames.de/images/gsgp/287/warframe-the-war-within-_2777542.jpg"
  },
  "World of Tanks (replays only)": {
    "source": "https://www.instant-gaming.com/en/1943-download-world-of-tanks-pc-mac-steam/",
    "image": "https://gaming-cdn.com/images/products/1943/screenshot/world-of-tanks-pc-mac-steam-wallpaper-1.jpg?v=1756115288"
  },
  "Path of Exile (watch only)": {
    "source": "https://store.steampowered.com/app/238960/Path_of_Exile/?l=thai",
    "image": "https://cdn.cloudflare.steamstatic.com/steam/apps/238960/ss_d3d5c8df61a7a52b8670b27dbe7c51d881388b61.1920x1080.jpg?t=1710285712"
  },
  "LunarLander": {
    "source": "https://medium.com/%40CalebMBowyer/setting-up-the-lunar-lander-reinforcement-learning-rl-environment-29d285aa9508",
    "image": "https://miro.medium.com/v2/resize%3Afit%3A1400/1%2Af1CHSNwr-E-oodTAW_C94w.png"
  }
};
