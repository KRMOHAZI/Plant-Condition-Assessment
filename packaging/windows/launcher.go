package main

import (
	"bufio"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"syscall"
	"time"
)

func run(root string, noBrowser bool) error {
	pythonName := "python"
	openBrowser := func(url string) *exec.Cmd { return exec.Command("xdg-open", url) }
	if runtime.GOOS == "windows" {
		pythonName = "python.exe"
		openBrowser = func(url string) *exec.Cmd {
			return exec.Command("rundll32.exe", "url.dll,FileProtocolHandler", url)
		}
	}

	python := filepath.Join(root, "runtime", pythonName)
	if _, err := os.Stat(python); err != nil {
		return fmt.Errorf("extract the complete LeafCheck folder before running the launcher: %w", err)
	}

	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return err
	}
	port := fmt.Sprint(listener.Addr().(*net.TCPAddr).Port)
	listener.Close()
	url := "http://127.0.0.1:" + port

	cmd := exec.Command(python, "-I", "-B", "-u", "-m", "streamlit", "run", filepath.Join(root, "app.py"),
		"--server.address=127.0.0.1", "--server.port="+port, "--server.headless=true",
		"--browser.gatherUsageStats=false", "--server.fileWatcherType=none")
	cmd.Dir = root
	cmd.Env = append(os.Environ(),
		"LEAFCHECK_ARTIFACTS="+filepath.Join(root, "artifacts"),
		"LEAFCHECK_SAMPLES="+filepath.Join(root, "samples"))
	cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr

	stop := make(chan os.Signal, 1)
	signal.Notify(stop, os.Interrupt, syscall.SIGTERM)
	defer signal.Stop(stop)
	if err := cmd.Start(); err != nil {
		return err
	}
	defer cmd.Process.Kill()
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()

	client := http.Client{Timeout: 500 * time.Millisecond, Transport: &http.Transport{}}
	defer client.CloseIdleConnections()
	tick := time.NewTicker(200 * time.Millisecond)
	defer tick.Stop()
	timeout := time.NewTimer(2 * time.Minute)
	defer timeout.Stop()

	fmt.Println("Starting LeafCheck...")
	for {
		select {
		case err := <-done:
			return fmt.Errorf("the application exited before it was ready (%v)", err)
		case <-stop:
			return nil
		case <-timeout.C:
			return fmt.Errorf("the application did not start within two minutes")
		case <-tick.C:
			response, err := client.Get(url + "/_stcore/health")
			if err != nil {
				continue
			}
			body, err := io.ReadAll(io.LimitReader(response.Body, 16))
			response.Body.Close()
			if err != nil || response.StatusCode != http.StatusOK || string(body) != "ok" {
				continue
			}
			fmt.Printf("LeafCheck is ready at %s\nKeep this window open while you use the app. Press Ctrl+C to stop.\n", url)
			if !noBrowser {
				go func() {
					if err := openBrowser(url).Run(); err != nil {
						fmt.Printf("Open %s in your browser.\n", url)
					}
				}()
			}
			select {
			case <-stop:
				return nil
			case err := <-done:
				return err
			}
		}
	}
}

func main() {
	exe, err := os.Executable()
	if err == nil {
		noBrowser := len(os.Args) == 2 && os.Args[1] == "--no-browser"
		err = run(filepath.Dir(exe), noBrowser)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "LeafCheck:", err)
		fmt.Fprintln(os.Stderr, "Press Enter to close this window.")
		_, _ = bufio.NewReader(os.Stdin).ReadString('\n')
		os.Exit(1)
	}
}
