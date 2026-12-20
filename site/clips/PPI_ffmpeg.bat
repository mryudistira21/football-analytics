@echo off
rem Auto-generated FFmpeg stream-copy clip cutter for PPI (no re-encode).
rem Put your master videos in D:\Video-Bola-Analis\<match_id>.mp4 (or edit VIDEO_DIR below).
set "VIDEO_DIR=D:\Video-Bola-Analis"
set "OUT_DIR=clips_PPI"
if not exist "%OUT_DIR%" mkdir "%OUT_DIR%"

if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 1919.20 -to 1927.20 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\01_donggala_persipani_r8_counter_press_win_1919s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 1301.00 -to 1309.00 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\02_donggala_persipani_r8_transition_risk_1301s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6560.20 -to 6568.60 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\03_donggala_persipani_r8_attack_chance_6560s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6531.10 -to 6538.00 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\04_donggala_persipani_r8_final_third_pass_6531s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 2336.60 -to 2342.60 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\05_donggala_persipani_r8_defensive_action_2336s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 2222.20 -to 2230.20 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\06_donggala_persipani_r8_counter_press_win_2222s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 1378.30 -to 1386.30 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\07_donggala_persipani_r8_transition_risk_1378s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6827.00 -to 6834.90 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\08_donggala_persipani_r8_attack_chance_6827s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6564.80 -to 6571.90 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\09_donggala_persipani_r8_final_third_pass_6564s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 3842.80 -to 3848.80 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\10_donggala_persipani_r8_defensive_action_3842s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 5086.70 -to 5094.70 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\11_donggala_persipani_r8_counter_press_win_5086s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 1550.80 -to 1558.80 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\12_donggala_persipani_r8_transition_risk_1550s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 7712.10 -to 7720.40 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\13_donggala_persipani_r8_attack_chance_7712s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6720.60 -to 6727.30 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\14_donggala_persipani_r8_final_third_pass_6720s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6423.60 -to 6429.60 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\15_donggala_persipani_r8_defensive_action_6423s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6268.10 -to 6276.10 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\16_donggala_persipani_r8_counter_press_win_6268s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 1732.40 -to 1740.40 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\17_donggala_persipani_r8_transition_risk_1732s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 7902.00 -to 7910.50 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\18_donggala_persipani_r8_attack_chance_7902s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 6825.60 -to 6832.70 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\19_donggala_persipani_r8_final_third_pass_6825s.mp4"
if exist "%VIDEO_DIR%\donggala_persipani_r8.mp4" ffmpeg -loglevel warning -ss 7063.20 -to 7069.20 -i "%VIDEO_DIR%\donggala_persipani_r8.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\20_donggala_persipani_r8_defensive_action_7063s.mp4"
echo Done. Clips saved in %OUT_DIR%\
pause
