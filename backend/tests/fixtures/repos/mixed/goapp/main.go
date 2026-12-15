package main

import (
	"fmt"

	"example.com/goapp/store"
)

// main wires the store and prints a user.
func main() {
	s := store.New()
	fmt.Println(s.Get("demo"))
}
