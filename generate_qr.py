import qrcode

url = "https://vehicle-app-826940418633.europe-west1.run.app/dashboard"

qr = qrcode.QRCode(
    version=1,
    error_correction=qrcode.constants.ERROR_CORRECT_H,
    box_size=10,
    border=4,
)

qr.add_data(url)
qr.make(fit=True)

img = qr.make_image(fill_color="black", back_color="white")
img.save("vehicle_app_qr.png")

print("✅ QR code généré : vehicle_app_qr.png")
