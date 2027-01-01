#include <LiquidCrystal_I2C.h>
#include <MFRC522.h>
#include <SPI.h>
#include <Wire.h>

// RFID Pins
#define SS_PIN 10
#define RST_PIN 9
MFRC522 rfid(SS_PIN, RST_PIN);

// Buzzer
#define BUZZER 7

// LCD (16x2 I2C)
LiquidCrystal_I2C lcd(0x27, 16, 2);

void setup() {
  Serial.begin(9600);
  SPI.begin();
  rfid.PCD_Init();

  pinMode(BUZZER, OUTPUT);
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Library System");
  Serial.println("Library System Started");
  delay(2000);

  lcd.clear();
  lcd.print("Ready to Scan");
  Serial.println("Ready to Scan");
}

void loop() {
  // Check for serial messages from the PC to update the LCD
  if (Serial.available() > 0) {
    String message = Serial.readStringUntil('\n');
    message.trim();
    if (message.length() > 0) {
      lcd.clear();
      // If message is long, split it to two lines
      if (message.length() > 16) {
        lcd.setCursor(0, 0);
        lcd.print(message.substring(0, 16));
        lcd.setCursor(0, 1);
        lcd.print(message.substring(16));
      } else {
        lcd.setCursor(0, 0);
        lcd.print(message);
      }
      // Beep twice for server messages (like success/error)
      digitalWrite(BUZZER, HIGH);
      delay(100);
      digitalWrite(BUZZER, LOW);
      delay(100);
      digitalWrite(BUZZER, HIGH);
      delay(100);
      digitalWrite(BUZZER, LOW);
    }
  }

  // Look for new cards
  if (!rfid.PICC_IsNewCardPresent())
    return;
  if (!rfid.PICC_ReadCardSerial())
    return;

  // Read UID
  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    // Pad to 2 chars just in case, typical for consistent HEX reading
    uid += String(rfid.uid.uidByte[i] < 0x10 ? "0" : "");
    uid += String(rfid.uid.uidByte[i], HEX);
  }
  uid.toUpperCase();

  // Send UID so Web Dashboard knows pure RFIDs for registration
  Serial.print("UID:");
  Serial.println(uid);

  // Default display when a card is scanned
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Scanned:");
  lcd.setCursor(0, 1);
  lcd.print(uid);

  // Buzzer beep
  digitalWrite(BUZZER, HIGH);
  delay(150);
  digitalWrite(BUZZER, LOW);

  // Halt PICC to prevent multiple rapid reads of the same card
  rfid.PICC_HaltA();

  // Wait a bit before allowing next scan to prevent bouncing
  delay(500);
}
