[app]
title = Central de Organização
package.name = agendainteligentepro
package.domain = br.com.agendainteligente
source.dir = .
source.include_exts = py,png,jpg,kv,json,atlas
version = 7.0.0
requirements = python3,kivy,plyer
orientation = all
fullscreen = 0
android.api = 35
android.minapi = 23
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True
android.permissions = READ_MEDIA_IMAGES,READ_EXTERNAL_STORAGE,POST_NOTIFICATIONS
android.private_storage = True

[buildozer]
log_level = 2
warn_on_root = 1
