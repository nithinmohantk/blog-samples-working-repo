package main

import (
	"crypto/tls"
	"fmt"
	"net"
	"os"
	"runtime"
	"time"
)

func main() {
	host := os.Args[1]
	fmt.Println("go", runtime.Version())
	dialer := &net.Dialer{Timeout: 20 * time.Second}
	conn, err := tls.DialWithDialer(dialer, "tcp", host+":443", &tls.Config{ServerName: host})
	if err != nil {
		fmt.Println("result: error", err)
		os.Exit(1)
	}
	defer conn.Close()
	state := conn.ConnectionState()
	fmt.Println("result:", tls.VersionName(state.Version), tls.CipherSuiteName(state.CipherSuite))
}
