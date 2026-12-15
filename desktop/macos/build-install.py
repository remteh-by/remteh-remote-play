#!/usr/bin/env python3
"""Build/install this Mac's private native Deckivo app, preserving private data."""
import argparse,json,os,platform,plistlib,shutil,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
DATA=Path.home()/'Library/Application Support/Deckivo'
PRIVATE=DATA/'private'
RUNTIME=DATA/'python'

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--build',type=int,default=30);parser.add_argument('--stage-only',action='store_true');parser.add_argument('--private-preview',action='store_true');parser.add_argument('--output-dir',type=Path);parser.add_argument('--no-install-deps',action='store_true');parser.add_argument('--runtime-dir',type=Path);args=parser.parse_args()
 runtime=args.runtime_dir or RUNTIME
 if sys.platform!='darwin' or platform.machine()!='arm64':raise SystemExit('This package targets the current Apple Silicon Mac.')
 os.umask(0o077)
 if not args.stage_only:PRIVATE.mkdir(parents=True,exist_ok=True);PRIVATE.chmod(0o700)
 if not (runtime/'bin/python').exists():
  subprocess.run([sys.executable,'-m','venv',str(runtime)],check=True)
 if not args.no_install_deps:subprocess.run([str(runtime/'bin/python'),'-m','pip','install','--disable-pip-version-check','-r',str(ROOT/'desktop/macos/requirements.txt')],check=True)
 subprocess.run([str(runtime/'bin/python'),'-c','import PyInstaller'],check=True)
 subprocess.run([sys.executable,str(ROOT/'scripts/validate-controller-lab.py'),'--check'],check=True)
 subprocess.run([sys.executable,str(ROOT/'scripts/generate-desktop-localizations.py'),'--check'],check=True)
 shared=ROOT/'desktop/linux';sys.path.insert(0,str(shared))
 from session import VERSION
 package=args.output_dir or DATA/'packaging';package.mkdir(parents=True,exist_ok=True)
 iconset=package/'Deckivo.iconset';iconset.mkdir(exist_ok=True)
 render='''from PyQt5.QtWidgets import QApplication\nfrom PyQt5.QtGui import QPainter,QImage\nfrom PyQt5.QtSvg import QSvgRenderer\nfrom pathlib import Path\nimport sys\napp=QApplication([]);svg=QSvgRenderer(sys.argv[1]);out=Path(sys.argv[2])\nfor size in (16,32,128,256,512):\n for scale in (1,2):\n  image=QImage(size*scale,size*scale,QImage.Format_ARGB32);image.fill(0);p=QPainter(image);svg.render(p);p.end();image.save(str(out/('icon_%dx%d%s.png'%(size,size,'@2x' if scale==2 else ''))))\n'''
 subprocess.run([str(runtime/'bin/python'),'-c',render,str(shared/'deckivo.svg'),str(iconset)],env={**os.environ,'QT_QPA_PLATFORM':'offscreen'},check=True)
 icon=package/'Deckivo.icns'
 subprocess.run(['iconutil','-c','icns',str(iconset),'-o',str(icon)],check=True)
 bridge=package/'libdeckivo-input.dylib'
 native_object=package/'input-core.o';mac_object=package/'native-input.o'
 subprocess.run(['clang','-Wall','-Wextra','-Werror','-O2','-mmacosx-version-min=13.0','-c',str(shared/'native/kbm-bridge.c'),'-o',str(native_object)],check=True)
 subprocess.run(['clang','-Wall','-Wextra','-Werror','-O2','-fobjc-arc','-mmacosx-version-min=13.0','-c',str(ROOT/'desktop/macos/native-input.m'),'-o',str(mac_object)],check=True)
 subprocess.run(['clang','-dynamiclib','-undefined','dynamic_lookup','-mmacosx-version-min=13.0','-framework','Cocoa','-framework','ApplicationServices','-framework','GameController',str(native_object),str(mac_object),'-o',str(bridge)],check=True)

 sdl_prefix=Path(os.environ.get('DECKIVO_TEST_SDL_PREFIX','/opt/homebrew/opt/sdl2'))
 sdl2=sdl_prefix/'lib/libSDL2.dylib'
 command=[str(runtime/'bin/python'),'-m','PyInstaller','--noconfirm','--clean','--windowed',
     '--name','Deckivo','--osx-bundle-identifier','by.remteh.deckivo','--icon',str(icon),
     '--distpath',str(package/'frozen'),'--workpath',str(package/'work'),'--specpath',str(package),
     '--paths',str(shared),'--add-data',str(shared/'assets')+':assets',
     '--add-binary',str(sdl2)+':assets/macos',
     '--add-binary',str(bridge)+':assets/macos',
     '--add-data',str(sdl_prefix/'LICENSE.txt')+':licenses/SDL2',
     '--add-data',str(shared/'deckivo.svg')+':.','--add-data',str(ROOT/'LICENSES')+':licenses']
 # SDL2-compat loads SDL3 dynamically; otool/PyInstaller cannot discover it.
 # Keep both libraries adjacent so @loader_path resolves without Homebrew.
 if b'SDL2COMPAT_' in sdl2.read_bytes():
  sdl3=Path('/opt/homebrew/opt/sdl3/lib/libSDL3.dylib')
  if not sdl3.is_file():raise SystemExit('SDL2-compat requires SDL3 in the application bundle')
  command+=['--add-binary',str(sdl3)+':assets/macos',
      '--add-data','/opt/homebrew/opt/sdl3/LICENSE.txt:licenses/SDL3']
 # The external helper runtime needs real source files after the GUI is frozen.
 for path in shared.glob('*.py'):command+=['--add-data',str(path)+':.']
 subprocess.run(command+[str(shared/'macos_main.py')],check=True)
 stage=package/'frozen/Deckivo.app';info_path=stage/'Contents/Info.plist'
 backend=stage/'Contents/Resources/assets/macos/libSDL2.dylib'
 identifiers=subprocess.check_output(['otool','-D',str(backend)],text=True).splitlines()[1:]
 if '@rpath/libSDL2-2.0.0.dylib' not in identifiers:raise SystemExit('Bundled SDL2 ID must be fixed at build time; users must not need developer tools.')
 info=plistlib.loads(info_path.read_bytes())
 info.update({'CFBundleDisplayName':'Deckivo','CFBundleShortVersionString':VERSION,'CFBundleVersion':str(args.build),
     'LSMinimumSystemVersion':'13.0','NSHighResolutionCapable':True,
     'NSLocalNetworkUsageDescription':'Deckivo connects to your PS5 and retrieves signed local updates.'})
 info_path.write_bytes(plistlib.dumps(info))
 # Strip Finder metadata only from the new staging bundle. Keep quarantine and user apps untouched.
 for name in ('com.apple.FinderInfo','com.apple.ResourceFork'):
  subprocess.run(['/usr/bin/xattr','-dr',name,str(stage)],check=True)
 subprocess.run(['/usr/bin/codesign','--force','--deep','--sign','-',str(stage)],check=True)
 subprocess.run(['/usr/bin/codesign','--verify','--deep','--strict',str(stage)],check=True)
 # Exercise the actual packaged backend in an isolated process. A missing
 # dynamic SDL dependency displays a modal alert instead of raising OSError.
 # The timeout makes that packaging failure a build error before publication.
 smoke='''import ctypes,sys\nlib=ctypes.CDLL(sys.argv[1]);lib.SDL_InitSubSystem.argtypes=[ctypes.c_uint32]\nassert lib.SDL_InitSubSystem(0x2200)==0\nlib.SDL_GameControllerUpdate();print("Bundled controller backend loaded");lib.SDL_Quit()\n'''
 subprocess.run([str(runtime/'bin/python'),'-c',smoke,str(backend)],
     env={k:v for k,v in os.environ.items() if not k.startswith(('SDL','DYLD_'))},
     timeout=20,check=True)
 if args.stage_only:
  print('Staged:',stage);return
 destination=Path.home()/'Applications/Deckivo.app';destination.parent.mkdir(exist_ok=True)
 if destination.exists():
  old=plistlib.loads((destination/'Contents/Info.plist').read_bytes())
  if old.get('CFBundleIdentifier')!='by.remteh.deckivo':raise SystemExit('Destination belongs to another application.')
  backup=PRIVATE/'rollback'/str(time.time_ns())/'Deckivo.app';backup.parent.mkdir(parents=True);destination.rename(backup)
 shutil.copytree(stage,destination,symlinks=True)
 channel={'base_url':'https://remteh-by.github.io/remteh-remote-play/updates/'}
 if args.private_preview:
  channel={'base_url':json.loads((Path.home()/'.codex/private/deckivo-updates/channel.json').read_text())['base_url'],'private_preview':True}
 (PRIVATE/'update-channel.json').write_text(json.dumps(channel));(PRIVATE/'update-channel.json').chmod(0o600)
 desktop=Path.home()/'Desktop/Deckivo.app'
 if not desktop.exists():desktop.symlink_to(destination)
 print('Installed:',destination)
 print('Pairing/preferences retained; source and update signing key are outside the app bundle.')
if __name__=='__main__':main()
