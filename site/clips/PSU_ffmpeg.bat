@echo off
rem Auto-generated FFmpeg stream-copy clip cutter for PSU (no re-encode).
rem Put your master videos in D:\Video-Bola-Analis\<match_id>.mp4 (or edit VIDEO_DIR below).
set "VIDEO_DIR=D:\Video-Bola-Analis"
set "OUT_DIR=clips_PSU"
if not exist "%OUT_DIR%" mkdir "%OUT_DIR%"

if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 3978.60 -to 3986.60 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\01_donggala_pasuruan_r1_counter_press_win_3978s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 1403.70 -to 1411.70 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\02_donggala_pasuruan_r1_transition_risk_1403s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 6643.80 -to 6650.80 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\03_donggala_pasuruan_r1_final_third_pass_6643s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 3979.90 -to 3985.90 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\04_donggala_pasuruan_r1_defensive_action_3979s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 4216.20 -to 4224.20 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\05_donggala_pasuruan_r1_counter_press_win_4216s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 1719.70 -to 1727.70 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\06_donggala_pasuruan_r1_transition_risk_1719s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 4709.50 -to 4717.30 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\07_donggala_pasuruan_r1_final_third_pass_4709s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 6521.60 -to 6527.60 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\08_donggala_pasuruan_r1_defensive_action_6521s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 5882.60 -to 5890.60 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\09_donggala_pasuruan_r1_counter_press_win_5882s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 1905.90 -to 1913.90 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\10_donggala_pasuruan_r1_transition_risk_1905s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 5127.90 -to 5137.50 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\11_donggala_pasuruan_r1_final_third_pass_5127s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 4875.10 -to 4881.10 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\12_donggala_pasuruan_r1_defensive_action_4875s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 1708.60 -to 1716.60 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\13_donggala_pasuruan_r1_counter_press_win_1708s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 1939.10 -to 1947.10 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\14_donggala_pasuruan_r1_transition_risk_1939s.mp4"
if exist "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" ffmpeg -loglevel warning -ss 4999.40 -to 5005.40 -i "%VIDEO_DIR%\donggala_pasuruan_r1.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\15_donggala_pasuruan_r1_defensive_action_4999s.mp4"
echo Done. Clips saved in %OUT_DIR%\
pause
