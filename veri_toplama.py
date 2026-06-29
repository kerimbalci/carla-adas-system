import carla
import random
import time
import numpy as np
import cv2
import os

# --- AYARLAR ---
SAVE_INTERVAL = 3.0  # Kaç saniyede bir fotoğraf kaydedilecek (10 saniye)
OUTPUT_FOLDER = 'yayali'
ARAC_SAYISI = 50     # Şehirdeki diğer araçlar
YAYA_SAYISI = 200    # Şehirdeki yayalar
IMAGE_WIDTH = 1920   # 1080p Yüksek Çözünürlük
IMAGE_HEIGHT = 1080

if not os.path.exists(OUTPUT_FOLDER):
    os.makedirs(OUTPUT_FOLDER)

def main():
    actor_list = []
    last_save_time = 0
    image_data = None # Ekranda göstermek için anlık kareyi tutacak değişken
    
    try:
        # CARLA'ya bağlan
        client = carla.Client('127.0.0.1', 2000)
        client.set_timeout(60.0)
        world = client.load_world('Town10HD_Opt')
        
        # Otopilotun sarsıntısız çalışması için SENKRON MODU AÇIYORUZ
        settings = world.get_settings()
        settings.synchronous_mode = True 
        settings.fixed_delta_seconds = 0.05 # Saniyede sabit 20 kare
        world.apply_settings(settings)
        
        traffic_manager = client.get_trafficmanager(8000)
        traffic_manager.set_synchronous_mode(True) # OTOPİLOT DA SENKRON OLMALI
        traffic_manager.set_global_distance_to_leading_vehicle(2.5)
        
        bp_lib = world.get_blueprint_library()
        spawn_points = world.get_map().get_spawn_points()
        
        # ---------------------------------------------------------
        # 1. ANA TOPLAYICI ARACI YARAT VE SAKİNLEŞTİR 
        # ---------------------------------------------------------
        ego_bp = bp_lib.find('vehicle.tesla.model3')
        ego_vehicle = None
        
        print("Ana araç güvenli bir noktaya yerleştiriliyor...")
        while ego_vehicle is None:
            ego_transform = random.choice(spawn_points)
            ego_vehicle = world.try_spawn_actor(ego_bp, ego_transform)
            
        actor_list.append(ego_vehicle)
        ego_vehicle.set_autopilot(True, traffic_manager.get_port())

        # 1. Şerit değiştirmeyi AKTİF ediyoruz (Kavşak dönüş şeritlerine girebilmesi için)
        traffic_manager.auto_lane_change(ego_vehicle, True) 

        # 2. Araca rastgele şerit değiştirme özgürlüğü veriyoruz (Sokak aralarına girmeyi tetikler)
        traffic_manager.random_left_lanechange_percentage(ego_vehicle, 30)  # %30 ihtimalle sola geç
        traffic_manager.random_right_lanechange_percentage(ego_vehicle, 30) # %30 ihtimalle sağa geç

        # 3. Yolları daha agresif keşfetmesi için öndeki aracı takip mesafesini daraltıyoruz
        traffic_manager.distance_to_leading_vehicle(ego_vehicle, 2.5)

        # Defansif Sürüş Ayarları
        traffic_manager.distance_to_leading_vehicle(ego_vehicle, 5.0) 
        traffic_manager.vehicle_percentage_speed_difference(ego_vehicle, 30.0) 
        traffic_manager.auto_lane_change(ego_vehicle, False) 
        traffic_manager.ignore_vehicles_percentage(ego_vehicle, 0) 
        traffic_manager.ignore_walkers_percentage(ego_vehicle, 0) 
        traffic_manager.ignore_lights_percentage(ego_vehicle, 0) 

        # --- 🚨 ÇARPIŞMA SENSÖRÜ VE KAZA KURTARMA SİSTEMİ 🚨 ---
        collision_bp = bp_lib.find('sensor.other.collision')
        collision_sensor = world.spawn_actor(collision_bp, carla.Transform(), attach_to=ego_vehicle)
        actor_list.append(collision_sensor)

        def on_collision(event):
            print(f"💥 KAZA! Çarpılan Nesne: {event.other_actor.type_id}")
            print("🔄 Araç kilitlenmemesi için yeni bir konuma ışınlanıyor...")
            new_spawn = random.choice(spawn_points)
            ego_vehicle.set_transform(new_spawn)
            ego_vehicle.set_target_velocity(carla.Vector3D(0, 0, 0))
            ego_vehicle.set_target_angular_velocity(carla.Vector3D(0, 0, 0))

        collision_sensor.listen(lambda event: on_collision(event))
        # -------------------------------------------------------

        # ---------------------------------------------------------
        # 2. DİĞER ARAÇLARI EKLE (AUDI, MUSTANG, TESLA KARMASI)
        # ---------------------------------------------------------
        print(f"{ARAC_SAYISI} adet karma araç (Audi, Mustang, Tesla) trafiğe ekleniyor...")
        
        istenen_modeller = [
            'vehicle.audi.tt',
            'vehicle.ford.mustang',
            'vehicle.tesla.model3'
        ]
        
        available_vehicle_bps = []
        for model_id in istenen_modeller:
            bp = bp_lib.find(model_id)
            if bp:
                available_vehicle_bps.append(bp)
        
        for i in range(ARAC_SAYISI):
            temp_bp = random.choice(available_vehicle_bps)
            # --- RENK AYARI BURADA YAPILIYOR ---
            if temp_bp.has_attribute('color'):
                # Blueprint içindeki kullanılabilir renk listesinden rastgele birini seçer
                color = random.choice(temp_bp.get_attribute('color').recommended_values)
                temp_bp.set_attribute('color', color)
            temp_spawn = random.choice(spawn_points)
            v = world.try_spawn_actor(temp_bp, temp_spawn)
            if v:
                v.set_autopilot(True, traffic_manager.get_port())
                actor_list.append(v)

        # ---------------------------------------------------------
        # 3. YAYALARI EKLE
        # ---------------------------------------------------------
        print(f"{YAYA_SAYISI} adet yaya kaldırımlara ekleniyor...")
        walker_bps = bp_lib.filter('walker.pedestrian.*')
        walker_controller_bp = bp_lib.find('controller.ai.walker')
        
        spawned_walkers = []
        spawned_controllers = []
        
        for i in range(YAYA_SAYISI):
            w_bp = random.choice(walker_bps)
            w_spawn = world.get_random_location_from_navigation()
            if w_spawn:
                walker = world.try_spawn_actor(w_bp, carla.Transform(w_spawn))
                if walker:
                    spawned_walkers.append(walker)
                    actor_list.append(walker)
                    
                    controller = world.spawn_actor(walker_controller_bp, carla.Transform(), walker)
                    spawned_controllers.append(controller)
                    actor_list.append(controller)

        # KRİTİK DÜZELTME: AI kontrolcülerin uyanması için dünyayı 1 kare ilerletiyoruz
        world.tick()
        
        for controller in spawned_controllers:
            controller.start()
            controller.go_to_location(world.get_random_location_from_navigation())
            controller.set_max_speed(1.3 + random.random())

        # ---------------------------------------------------------
        # 4. KAMERAYI BAĞLA VE EKRANA YANSIT
        # ---------------------------------------------------------
        cam_bp = bp_lib.find('sensor.camera.rgb')
        cam_bp.set_attribute('image_size_x', str(IMAGE_WIDTH))
        cam_bp.set_attribute('image_size_y', str(IMAGE_HEIGHT))
        cam_bp.set_attribute('fov', '90')
        cam_bp.set_attribute('motion_blur_intensity', '0.0')
        cam_bp.set_attribute('motion_blur_max_distortion', '0.0')
        cam_bp.set_attribute('motion_blur_min_object_screen_size', '0.0')
        cam_transform = carla.Transform(carla.Location(x=1.5, z=1.4), carla.Rotation(pitch=0.0))
        camera = world.spawn_actor(cam_bp, cam_transform, attach_to=ego_vehicle)
        actor_list.append(camera)
        
        def process_img(image):
            nonlocal last_save_time, image_data
            
            # Görüntüyü çevir
            array = np.frombuffer(image.raw_data, dtype=np.dtype("uint8"))
            array = np.reshape(array, (image.height, image.width, 4))
            array = array[:, :, :3] # Sadece BGR
            
            # Ana döngüde ekrana basılması için global değişkene kopyala
            image_data = array.copy()
            
            curr = time.time()
            if curr - last_save_time >= SAVE_INTERVAL:
                img_name = f"img_{int(curr*100)}.jpg"
                img_path = os.path.join(OUTPUT_FOLDER, img_name)
                cv2.imwrite(img_path, array)
                print(f"[{time.strftime('%H:%M:%S')}] Fotoğraf çekildi: {img_name}")
                last_save_time = curr

        camera.listen(lambda image: process_img(image))
        
        print("\n" + "="*50)
        print(f"🚗 SİMÜLASYON BAŞLADI!")
        print(f"📸 Görüntüler '{OUTPUT_FOLDER}' klasörüne kaydediliyor.")
        print("🛑 Çıkmak için açılan kamera penceresindeyken 'Q' tuşuna basın.")
        print("="*50 + "\n")
        last_weather_time = time.time()
        
        # Ana döngü - Hem simülasyonu çalıştırır hem de ekrana görüntüyü basar
        while True:
            # Oyunu saniyede 20 kare hızında manuel ilerletiyoruz
            world.tick()
            
            
            # --- RASTGELE HAVA DURUMU DÖNGÜSÜ ---
            if time.time() - last_weather_time >= 15.0: 
                weather_presets = [
                    carla.WeatherParameters.ClearNoon,     # Güneşli
                    carla.WeatherParameters.HardRainNoon,  # Sağanak Yağmur
                    carla.WeatherParameters.ClearSunset,   # Akşam Güneşi (Işık parlaması)
                    carla.WeatherParameters.CloudyNoon,    # Bulutlu
                    carla.WeatherParameters.WetCloudyNoon  # Islak Zemin ve Puslu Hava
                ]
                world.set_weather(random.choice(weather_presets))
                print("🌦️ Hava durumu çeşitlendirildi.")
                last_weather_time = time.time()
            
            if image_data is not None:
                # Ekranda daha net görmek için 1280x960 civarına oranlıyoruz (Gerçek kayıt 1080p kalacak)
                gosterilecek_kare = cv2.resize(image_data, (1280, 720))
                
                # Çıkış bilgisi ekleyelim
                cv2.putText(gosterilecek_kare, "Veri Toplaniyor... Cikmak icin 'Q' bas", (10, 30), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                cv2.imshow("Veri Toplama Kamerasi", gosterilecek_kare)
                
                # 'Q' tuşuna basılırsa döngüyü kır ve çık
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    print("\nQ tuşuna basıldı. Veri toplama durduruluyor...")
                    break

    except Exception as e:
        print(f"Bir hata oluştu: {e}")
    finally:
        print("Sistem temizleniyor (Araçlar, yayalar ve kameralar siliniyor)...")
        # Senkron modu normale döndür
        if 'world' in locals() and world is not None:
            settings = world.get_settings()
            settings.synchronous_mode = False
            world.apply_settings(settings)
        # Toplu silme
        client.apply_batch([carla.command.DestroyActor(x) for x in actor_list])
        cv2.destroyAllWindows() 
        print("Tüm aktörler silindi. Kapanış başarılı!")

if __name__ == '__main__':
    main()