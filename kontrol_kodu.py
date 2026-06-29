import carla
import time
import numpy as np
import cv2
import os
import random
import math
import json
from ultralytics import YOLO

# --- AYARLAR ---
MODEL_WEIGHTS_PATH = r'C:\Users\okanb\OneDrive\Masaüstü\bitirme_projesi\Carla_Model.pt'
DATA_FILE_PATH = r'C:\Users\okanb\OneDrive\Masaüstü\bitirme_projesi\veriler.json'
DEVICE = 'cuda:0'
ARAC_SAYISI = 30

# --- MODEL YÜKLEME ---
MODEL = None
if os.path.exists(MODEL_WEIGHTS_PATH):
    print("YOLOv8 Modeli yükleniyor...")
    MODEL = YOLO(MODEL_WEIGHTS_PATH)
    print("YOLOv8 ısınıyor...")
    dummy_image = np.zeros((480, 640, 3), dtype=np.uint8)
    MODEL(dummy_image, verbose=False, device=DEVICE)
    print("YOLOv8 hazır!")
else:
    print(f"HATA: Model bulunamadı! {MODEL_WEIGHTS_PATH}")

# --- GLOBAL DEĞİŞKENLER ---
vehicle = None
world = None
image_data = None
depth_data = None
actor_list = []

# ============================================================
# DÜZELTME 1: ŞERİT HESAPLAMA - VİRAJ DÜZELTME
# Sorun: Virajlarda şerit poligonu kayıyordu çünkü kamera
# transform'u sadece pozisyon offseti ile hesaplanıyordu,
# aracın rotasyonu doğru uygulanmıyordu.
# Çözüm: get_lane_polygon_3d fonksiyonu zaten world_map
# waypoint'lerini kullandığı için doğru. Asıl sorun
# world_to_camera_pixel'deki transform hesabındaydı.
# Camera transform'u artık carla Actor'dan direkt alınıyor.
# ============================================================

def get_lane_polygon_3d(vehicle, world_map, lookahead=35, step=1.5):
    """
    Aracın bulunduğu şeridin 3D dünya koordinatlarında sol ve sağ
    sınır noktalarını döndürür.

    DÜZELTME: step azaltıldı (2.0→1.5) ve lookahead kısaltıldı (40→35)
    böylece virajlarda daha sık waypoint alarak kayma azaltılır.
    Ayrıca lane_width hesabı waypoint bazlı güncelleniyor (sabit değil).
    """
    sol_noktalar = []
    sag_noktalar = []

    current_wp = world_map.get_waypoint(
        vehicle.get_location(),
        project_to_road=True,
        lane_type=carla.LaneType.Driving
    )

    if current_wp is None:
        return [], []

    wp = current_wp
    mesafe = 0.0

    while mesafe < lookahead:
        # Her waypoint için güncel şerit genişliği al (virajlarda değişebilir)
        lane_width = wp.lane_width
        half_width = (lane_width / 2.0) * 0.88  # %88 — biraz içeride kal

        # Waypoint yaw'ından SAĞ vektörü hesapla
        yaw = math.radians(wp.transform.rotation.yaw)
        # CARLA koordinat sistemi: X ileri, Y sağ (sol el kuralı)
        # Sağ vektör = yaw'a dik, sağa bakan
        sag_x = math.cos(math.radians(wp.transform.rotation.yaw + 90))
        sag_y = math.sin(math.radians(wp.transform.rotation.yaw + 90))

        merkez = wp.transform.location

        sol = carla.Location(
            x=merkez.x - sag_x * half_width,
            y=merkez.y - sag_y * half_width,
            z=merkez.z + 0.25
        )
        sag = carla.Location(
            x=merkez.x + sag_x * half_width,
            y=merkez.y + sag_y * half_width,
            z=merkez.z + 0.25
        )

        sol_noktalar.append(sol)
        sag_noktalar.append(sag)

        sonraki = wp.next(step)
        if not sonraki:
            break
        wp = sonraki[0]
        mesafe += step

    return sol_noktalar, sag_noktalar


def nesne_serit_icinde_mi(nesne_location, sol_noktalar, sag_noktalar):
    """
    Verilen 3D konumun şerit polygonu içinde olup olmadığını kontrol eder.
    """
    if len(sol_noktalar) < 2 or len(sag_noktalar) < 2:
        return False

    polygon = []
    for p in sol_noktalar:
        polygon.append((p.x, p.y))
    for p in reversed(sag_noktalar):
        polygon.append((p.x, p.y))

    px, py = nesne_location.x, nesne_location.y
    n = len(polygon)
    icinde = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi) + xi):
            icinde = not icinde
        j = i

    return icinde


def world_to_camera_pixel(world_location, camera_actor, image_w=1920, image_h=1080, fov=90.0):
    """
    3D dünya koordinatını 2D kamera pikseline yansıtır.

    DÜZELTME: camera_transform yerine camera_actor kullanılıyor.
    carla Actor'ın get_transform() metodu doğru dünya transformunu
    (pozisyon + rotasyon) döndürür. Önceki versiyon sadece pozisyon
    offseti alıyordu, rotasyonu tam uygulamıyordu — virajda kayıyordu.
    """
    camera_transform = camera_actor.get_transform()
    inv = camera_transform.get_inverse_matrix()

    wx = world_location.x
    wy = world_location.y
    wz = world_location.z

    # Homojen koordinat dönüşümü (tam 4x4 matrix)
    x_cam = inv[0][0]*wx + inv[0][1]*wy + inv[0][2]*wz + inv[0][3]
    y_cam = inv[1][0]*wx + inv[1][1]*wy + inv[1][2]*wz + inv[1][3]
    z_cam = inv[2][0]*wx + inv[2][1]*wy + inv[2][2]*wz + inv[2][3]

    # CARLA: UE4 koordinat → Kamera koordinat
    # İleri=x_cam, Sağ=y_cam, Yukarı=z_cam (UE sol el)
    # Kamera: İleri=Z_c, Sağ=X_c, Aşağı=Y_c
    X_c = y_cam
    Y_c = -z_cam
    Z_c = x_cam

    if Z_c <= 0.1:
        return None

    f = image_w / (2.0 * math.tan(math.radians(fov / 2.0)))
    cx = image_w / 2.0
    cy = image_h / 2.0

    u = int(cx + f * X_c / Z_c)
    v = int(cy + f * Y_c / Z_c)

    if u < 0 or u >= image_w or v < 0 or v >= image_h:
        return None

    return (u, v)


def draw_lane_overlay(frame, sol_noktalar, sag_noktalar, camera_actor):
    """
    3D şerit noktalarını kamera görüntüsüne yeşil yarı saydam overlay olarak çizer.
    """
    if len(sol_noktalar) < 2 or len(sag_noktalar) < 2:
        return frame

    overlay = frame.copy()
    polygon_pixels = []

    sol_pixels = []
    for p in sol_noktalar:
        px = world_to_camera_pixel(p, camera_actor)
        if px:
            sol_pixels.append(px)
            polygon_pixels.append(px)

    sag_pixels = []
    for p in sag_noktalar:
        px = world_to_camera_pixel(p, camera_actor)
        if px:
            sag_pixels.append(px)

    polygon_pixels += list(reversed(sag_pixels))

    if len(polygon_pixels) >= 3:
        pts = np.array(polygon_pixels, dtype=np.int32)
        cv2.fillPoly(overlay, [pts], (0, 200, 0))

        if len(sol_pixels) >= 2:
            for i in range(len(sol_pixels) - 1):
                cv2.line(overlay, sol_pixels[i], sol_pixels[i+1], (255, 255, 0), 3)
        if len(sag_pixels) >= 2:
            for i in range(len(sag_pixels) - 1):
                cv2.line(overlay, sag_pixels[i], sag_pixels[i+1], (255, 255, 0), 3)

    cv2.addWeighted(overlay, 0.4, frame, 0.6, 0, frame)
    return frame


# ============================================================
# PARSE FONKSİYONLARI
# ============================================================

def parse_depth(image):
    array = np.frombuffer(image.raw_data, dtype=np.dtype("uint8"))
    array = np.reshape(array, (image.height, image.width, 4))
    array = array[:, :, :3]
    B = array[:, :, 0].astype(np.float64)
    G = array[:, :, 1].astype(np.float64)
    R = array[:, :, 2].astype(np.float64)
    normalized_depth = (R + G * 256.0 + B * 256.0 * 256.0) / (256.0 * 256.0 * 256.0 - 1.0)
    return normalized_depth * 1000.0

def depth_callback(image):
    global depth_data
    depth_data = parse_depth(image)

def parse_image(image):
    array = np.frombuffer(image.raw_data, dtype=np.dtype("uint8"))
    array = np.reshape(array, (image.height, image.width, 4))
    return array[:, :, :3].copy()

def camera_callback(image):
    global image_data
    image_data = parse_image(image)

def pikselden_3d_dunyaya(cx, cy, derinlik, camera_actor):
    """
    DÜZELTME: camera_actor kullanılarak güncel transform alınır.
    """
    fov = 90.0
    width, height = 1920.0, 1080.0
    f = width / (2.0 * math.tan(fov * math.pi / 360.0))
    z_cam = derinlik
    x_cam = (cx - width / 2.0) * z_cam / f
    y_cam = (cy - height / 2.0) * z_cam / f
    lokasyon_3d = carla.Location(x=z_cam, y=x_cam, z=-y_cam)
    camera_actor.get_transform().transform(lokasyon_3d)
    return lokasyon_3d



SINIF_ESLESTIRME = {
    # Araçlar
    'vehicle': 'vehicle',
    'car': 'vehicle',
    'truck': 'vehicle',
    'bus': 'vehicle',
    'motorcycle': 'vehicle',
    'bicycle': 'vehicle',
    # Yayalar
    'pedestrian': 'pedestrian',
    'person': 'pedestrian',
    'walker': 'pedestrian',
    # Trafik ışıkları
    'traffic_light': 'traffic_light',
    'trafficlight': 'traffic_light',
    'traffic light': 'traffic_light',
    'light': 'traffic_light',
    # Dur tabelası
    'stop_sign': 'stop_sign',
    'stop': 'stop_sign',
    'dur': 'stop_sign',
    # Yön tabelaları
    'turn_right': 'turn_right',
    'right': 'turn_right',
    'sag': 'turn_right',
    'turn_left': 'turn_left',
    'left': 'turn_left',
    'sol': 'turn_left',
}


def sinifi_normalize_et(sinif_adi):
    """Ham sınıf adını normalize eder."""
    anahtar = sinif_adi.lower().strip()
    return SINIF_ESLESTIRME.get(anahtar, sinif_adi)


def get_yolo_predictions(image_np, depth_np, sol_noktalar, sag_noktalar, camera_actor):
    """
    YOLO tespiti yapar. Şerit içindeki nesneleri filtreler.
    Araç, yaya, trafik ışığı ve tabela için ayrı mesafe/uyarı döndürür.
    """
    global MODEL
    tespitler = []

    if not MODEL:
        return image_np, tespitler, 999.0, 999.0, 999.0, [], []

    results = MODEL(image_np, verbose=False, device=DEVICE, conf=0.4)
    annotated_frame = results[0].plot()

    en_yakin_arac_mesafe   = 999.0
    en_yakin_yaya_mesafe   = 999.0
    en_yakin_isik_mesafe   = 999.0
    en_yakin_arac_konum    = None
    en_yakin_yaya_konum    = None
    en_yakin_isik_konum    = None
    tabelalar              = []   
    aktif_isik_rengi       = []   

    for box in results[0].boxes:
        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
        cls_id = int(box.cls[0].cpu().numpy())
        ham_sinif = MODEL.names[cls_id]
        sinif_adi = sinifi_normalize_et(ham_sinif)

        cx = int((x1 + x2) / 2)
        cy = int((y1 + y2) / 2)

        if depth_np is None:
            continue

        cy_safe = min(cy, depth_np.shape[0] - 1)
        cx_safe = min(cx, depth_np.shape[1] - 1)
        mesafe = depth_np[cy_safe, cx_safe]

        if mesafe > 150 or mesafe < 0.5:
            continue

        # Tabelalar için şerit filtresi uygulamak zorunda değiliz
        # (yol kenarında olabilirler), ama mesafeye göre alırız
        if sinif_adi in ('stop', 'sag_donus', 'sol_donus'):
            if mesafe < 60:
                if sinif_adi not in tabelalar:
                    tabelalar.append(sinif_adi)
                    # Tabela uyarısı ekrana yaz
                    tabela_metinler = {
                        'stop_sign':  'DUR TABELASI',
                        'turn_right': 'SAGA DON',
                        'turn_left':  'SOLA DON',
                    }
                    cv2.putText(
                        annotated_frame,
                        f"{tabela_metinler.get(sinif_adi, sinif_adi)}: {mesafe:.1f}m",
                        (int(x1), int(y1) - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2
                    )
            tespitler.append(sinif_adi)
            continue  # Şerit filtresi atla

        # 3D konum hesapla
        konum_3d = pikselden_3d_dunyaya(cx, cy, mesafe, camera_actor)

        # Trafik ışığı: şerit içinde veya çok yakınında olabilir,
        # şerit filtresi daha geniş tutulur
        if sinif_adi == 'traffic_light_red':
            if mesafe < 80:
                if mesafe < en_yakin_isik_mesafe:
                    en_yakin_isik_mesafe = mesafe
                    en_yakin_isik_konum = (int(x1), int(y1) - 10)
                tespitler.append(sinif_adi)
               
            continue

        # Şerit filtresi — araç ve yaya için
        if not nesne_serit_icinde_mi(konum_3d, sol_noktalar, sag_noktalar):
            continue

        tespitler.append(sinif_adi)

        if sinif_adi == 'vehicle':
            if mesafe < en_yakin_arac_mesafe:
                en_yakin_arac_mesafe = mesafe
                en_yakin_arac_konum = (int(x1), int(y1) + 25)

        elif sinif_adi == 'pedestrian':
            if mesafe < en_yakin_yaya_mesafe:
                en_yakin_yaya_mesafe = mesafe
                en_yakin_yaya_konum = (int(x1), int(y1) + 25)

    # Uyarı metinleri
    if en_yakin_arac_mesafe < 100 and en_yakin_arac_konum:
        cv2.putText(
            annotated_frame,
            f"ONUMUZDEKI ARAC: {en_yakin_arac_mesafe:.1f}m",
            en_yakin_arac_konum,
            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2
        )

    if en_yakin_yaya_mesafe < 60 and en_yakin_yaya_konum:
        cv2.putText(
            annotated_frame,
            f"YAYA: {en_yakin_yaya_mesafe:.1f}m",
            en_yakin_yaya_konum,
            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 128, 0), 2
        )

    return (
        annotated_frame,
        tespitler,
        en_yakin_arac_mesafe,
        en_yakin_yaya_mesafe,
        en_yakin_isik_mesafe,
        tabelalar,
        aktif_isik_rengi
    )


# ============================================================
# ANA SİMÜLASYON
# ============================================================

def run_simulation():
    global vehicle, world, actor_list, image_data

    # Kamera aktörünü dışarıda tutacağız (world_to_camera_pixel için)
    camera_actor = None

    try:
        client = carla.Client('127.0.0.1', 2000)
        client.set_timeout(60.0)
        world = client.get_world()
        world_map = world.get_map()

        settings = world.get_settings()
        settings.synchronous_mode = True
        settings.fixed_delta_seconds = 0.05
        settings.tile_stream_distance = 500.0
        world.apply_settings(settings)

        traffic_manager = client.get_trafficmanager(8000)
        traffic_manager.set_synchronous_mode(True)

        bp_lib = world.get_blueprint_library()
        spawn_points = world.get_map().get_spawn_points()

        # --- ARAÇ ---
        veh_bp = bp_lib.find('vehicle.tesla.model3')
        spawn_point = spawn_points[16]
        vehicle = world.spawn_actor(veh_bp, spawn_point)
        actor_list.append(vehicle)
        vehicle.set_autopilot(True, traffic_manager.get_port())
        traffic_manager.set_desired_speed(vehicle, 30.0)
        traffic_manager.distance_to_leading_vehicle(vehicle, 5.0)
        traffic_manager.ignore_lights_percentage(vehicle, 0)
        traffic_manager.ignore_walkers_percentage(vehicle, 0)

        # --- RGB KAMERA ---
        cam_bp = bp_lib.find('sensor.camera.rgb')
        cam_bp.set_attribute('image_size_x', '1920')
        cam_bp.set_attribute('image_size_y', '1080')
        cam_bp.set_attribute('fov', '90')
        cam_transform = carla.Transform(carla.Location(x=1.5, z=1.4), carla.Rotation(pitch=0.0))
        camera_actor = world.spawn_actor(cam_bp, cam_transform, attach_to=vehicle)
        actor_list.append(camera_actor)
        camera_actor.listen(lambda img: camera_callback(img))

        # --- DERİNLİK KAMERASI ---
        depth_bp = bp_lib.find('sensor.camera.depth')
        depth_bp.set_attribute('image_size_x', '1920')
        depth_bp.set_attribute('image_size_y', '1080')
        depth_bp.set_attribute('fov', '90')
        depth_camera = world.spawn_actor(depth_bp, cam_transform, attach_to=vehicle)
        actor_list.append(depth_camera)
        depth_camera.listen(lambda img: depth_callback(img))

        # --- DİĞER ARAÇLAR ---
        print(f"{ARAC_SAYISI} araç ekleniyor...")
        istenen_modeller = ['vehicle.audi.tt', 'vehicle.ford.mustang', 'vehicle.tesla.model3']
        available_vehicle_bps = [bp_lib.find(m) for m in istenen_modeller if bp_lib.find(m)]
        random.shuffle(spawn_points)
        eklenen = 0
        for sp in spawn_points:
            if eklenen >= ARAC_SAYISI: break
            if sp.location.distance(vehicle.get_location()) < 5.0: continue
            v = world.try_spawn_actor(random.choice(available_vehicle_bps), sp)
            if v:
                v.set_autopilot(True, traffic_manager.get_port())
                actor_list.append(v)
                eklenen += 1

        # --- YAYALAR ---
        print("Yayalar ekleniyor...")
        walker_blueprints = bp_lib.filter('walker.pedestrian.*')
        walker_controller_bp = bp_lib.find('controller.ai.walker')
        spawned_controllers = []

        for _ in range(50):
            w_bp = random.choice(walker_blueprints)
            loc = world.get_random_location_from_navigation()
            if loc:
                walker = world.try_spawn_actor(w_bp, carla.Transform(loc))
                if walker:
                    actor_list.append(walker)
                    ctrl = world.spawn_actor(walker_controller_bp, carla.Transform(), walker)
                    spawned_controllers.append(ctrl)
                    actor_list.append(ctrl)

        world.tick()
        for ctrl in spawned_controllers:
            ctrl.start()
            ctrl.go_to_location(world.get_random_location_from_navigation())
            ctrl.set_max_speed(1.5 + random.random())

        # --- HAVA DURUMU ---
        hava_durumlari = [
            carla.WeatherParameters.ClearNoon,
            carla.WeatherParameters.HardRainNoon,
            carla.WeatherParameters.ClearSunset,
            carla.WeatherParameters.CloudyNoon,
            carla.WeatherParameters.WetCloudyNoon
        ]
        mevcut_hava_indeksi = 0
        world.set_weather(hava_durumlari[0])
        son_hava_degisimi = time.time()

        print("\n--- OTONOM SÜRÜŞ BAŞLADI ---")
        print("Çıkmak için 'q' tuşuna basınız.")

        while True:
            world.tick()

            # Hava değişimi
            if time.time() - son_hava_degisimi >= 20.0:
                mevcut_hava_indeksi = (mevcut_hava_indeksi + 1) % len(hava_durumlari)
                world.set_weather(hava_durumlari[mevcut_hava_indeksi])
                son_hava_degisimi = time.time()
                print(f"Hava değişti! (İndeks: {mevcut_hava_indeksi})")

            if image_data is None or depth_data is None:
                continue

            # --- ŞERİT NOKTALARINI HESAPLA ---
            sol_noktalar, sag_noktalar = get_lane_polygon_3d(
                vehicle, world_map, lookahead=35, step=1.5
            )

            # --- KARE İŞLE ---
            (islenmis_kare,
             tespitler,
             en_yakin_arac_mesafe,
             en_yakin_yaya_mesafe,
             en_yakin_isik_mesafe,
             tabelalar,
             _) = get_yolo_predictions(
                image_data, depth_data,
                sol_noktalar, sag_noktalar,
                camera_actor          # <-- Actor geçildi, transform değil
            )

            # --- ŞERİT OVERLAY ÇİZ ---
            islenmis_kare = draw_lane_overlay(
                islenmis_kare,
                sol_noktalar, sag_noktalar,
                camera_actor           # <-- Actor geçildi
            )

            # --- HIZ ---
            v_vel = vehicle.get_velocity()
            hiz_kmh = int(3.6 * math.sqrt(v_vel.x**2 + v_vel.y**2 + v_vel.z**2))
            cv2.putText(islenmis_kare, f"HIZ: {hiz_kmh} km/h", (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)

            # --- VERİYİ DOSYAYA YAZ ---
            try:
                with open(DATA_FILE_PATH, 'w') as f:
                    json.dump({
                        "hiz": hiz_kmh,
                        "tespitler": tespitler,
                        "arac_mesafe":  round(en_yakin_arac_mesafe, 1)  if en_yakin_arac_mesafe  < 999.0 else None,
                        "yaya_mesafe":  round(en_yakin_yaya_mesafe, 1)  if en_yakin_yaya_mesafe  < 999.0 else None,
                        "isik_mesafe":  round(en_yakin_isik_mesafe, 1)  if en_yakin_isik_mesafe  < 999.0 else None,
                        "tabelalar":    tabelalar,   # ['stop_sign', 'turn_right', ...]
                    }, f)
            except Exception:
                pass

            gosterilecek = cv2.resize(islenmis_kare, (1280, 720))
            cv2.imshow("CARLA YOLOv8 Surus", gosterilecek)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    except Exception as e:
        print(f"Hata: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print("Kapatılıyor...")
        if world:
            s = world.get_settings()
            s.synchronous_mode = False
            world.apply_settings(s)
        for actor in actor_list:
            if actor.is_alive:
                actor.destroy()
        cv2.destroyAllWindows()


if __name__ == '__main__':
    run_simulation()