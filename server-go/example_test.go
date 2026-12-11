package wasla_test

import (
	"context"
	"log"
	"os"

	wasla "github.com/TodiDigitalServices/wasla/server-go"
)

func Example() {
	fcm, err := wasla.FCMFromFile("/secure/firebase-service-account.json")
	if err != nil {
		log.Fatal(err)
	}
	apns, err := wasla.APNsFromFile("/secure/AuthKey_ABC123DEFG.p8", "ABC123DEFG", "TEAM123456", "com.example.app")
	if err != nil {
		log.Fatal(err)
	}
	w, err := wasla.New(wasla.Config{
		FCM:  fcm,
		HMS:  wasla.NewHMS(os.Getenv("HMS_APP_ID"), os.Getenv("HMS_APP_SECRET")),
		APNs: apns,
	})
	if err != nil {
		log.Fatal(err)
	}
	defer w.Close()

	// device is what the app sent you.
	device := wasla.Device{Provider: "hms", Token: "..."}
	r := w.Send(context.Background(), device, wasla.Message{
		Title: "طلبك وصل",
		Body:  "Order #7 is at your door",
		Data:  map[string]string{"orderId": "7"},
	})
	if !r.OK && r.InvalidToken {
		// delete the device from your database
	}
}
