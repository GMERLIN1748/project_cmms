# project_cmms
****เว็บไซต์ระบบบริหารจัดการการซ่อมบำรุงเครื่องจักร****

## เทคโนโลยีที่ใช้
- Python 3 + Flask
- SQLite (ฐานข้อมูล)
- Bootstrap 5 (UI)

## ฟังก์ชันหลัก
- เข้าสู่ระบบ/ออกจากระบบ แบ่งสิทธิ์ 2 บทบาท
- จัดการข้อมูลเครื่องจักร (เพิ่ม / แสดง / แก้ไข / ลบ)
- ค้นหาเครื่องจักรจากรหัสหรือชื่อ
- แจ้งชำรุดพร้อมระบุอาการ และแนบรูป (อัปโหลดไฟล์หรือใส่ URL)
- ช่างรับงานซ่อม (กำลังซ่อม) และบันทึกวันที่ซ่อม วิธีแก้ไข แล้วเปลี่ยนสถานะกลับเป็นปกติ
- ดูประวัติการซ่อมย้อนหลังรายเครื่อง และหน้าประวัติรวมที่ค้นหาได้
- Dashboard แสดงจำนวนเครื่องทั้งหมด / ปกติ / ชำรุด / กำลังซ่อม

## สิทธิ์การใช้งาน
| ฟังก์ชัน | หัวหน้างาน (admin) | ช่างซ่อมบำรุง (technician) |
|---|---|---|
| Dashboard | ✅ | ❌ |
| เพิ่ม/แก้ไข/ลบเครื่องจักร | ✅ | ❌ |
| ดูรายการ ค้นหา ดูประวัติ แจ้งชำรุด | ✅ | ✅ |
| รับงานซ่อม / บันทึกซ่อมเสร็จ | ❌ | ✅ |

## ลำดับสถานะเครื่องจักร
ปกติ → (แจ้งชำรุด) → ชำรุด → (ช่างรับงาน) → กำลังซ่อม → (บันทึกการซ่อม) → ปกติ

## ER-Diagram
<img width="829" height="849" alt="Untitled Diagram drawio" src="https://github.com/user-attachments/assets/4b870875-8d08-4714-98c9-9ba51337527d" />

## Mockup
## Admin
**หน้า Dashboard**
<img width="1322" height="727" alt="image" src="https://github.com/user-attachments/assets/d75d1b2b-5a98-4294-89d8-3dc5d64e6a0d" />



**หน้าฟอร์มอัปเดตสถานะเครื่องจักร**
<img width="1312" height="730" alt="image" src="https://github.com/user-attachments/assets/2bc31b37-af10-4d93-b582-636a2856c1d5" />
## Technician

**หน้าฟอร์มอัปเดตสถานะเครื่องจักร**
<img width="1285" height="735" alt="image" src="https://github.com/user-attachments/assets/4886dd6c-460b-45da-b536-4e4fd071db02" />



## วิธีติดตั้งและรัน
```bash
python -m venv venv
venv\Scripts\activate        # Windows  (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```
เปิดเบราว์เซอร์ที่ http://127.0.0.1:5000

ฐานข้อมูล `cmms.db` และข้อมูลตัวอย่างจะถูกสร้างอัตโนมัติเมื่อรันครั้งแรก

## บัญชีสำหรับทดสอบ
| บทบาท | Username | Password |
|---|---|---|
| หัวหน้างาน | admin | admin123 |
| ช่างซ่อมบำรุง | tech | tech123 |

## โครงสร้างโปรเจกต์
```
├── app.py            # routes และ logic ทั้งหมด
├── schema.sql        # โครงสร้างฐานข้อมูล
├── requirements.txt
├── templates/        # หน้า HTML (Jinja2)
├── static/           # style.css และ uploads/ (รูปที่อัปโหลด)
└── docs/             # ER-Diagram และ Mockup
```

## ผู้จัดทำ
นายกฤติน อินทร์ตระกูล 673450030-6
