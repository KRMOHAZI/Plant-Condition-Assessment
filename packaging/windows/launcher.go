package main

import (
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

const (
	appTitle     = "LeafCheck · 식물 잎 건강 분석"
	startupTitle = "LeafCheck 시작 중"
	startupLimit = 45 * time.Second
	restartCode  = 75
)

var (
	user32       = syscall.NewLazyDLL("user32.dll")
	createWindow = user32.NewProc("CreateWindowExW")
	showWindow   = user32.NewProc("ShowWindow")
	destroy      = user32.NewProc("DestroyWindow")
	isWindow     = user32.NewProc("IsWindow")
	foreground   = user32.NewProc("SetForegroundWindow")
	findWindow   = user32.NewProc("FindWindowExW")
	windowOwner  = user32.NewProc("GetWindowThreadProcessId")
	isVisible    = user32.NewProc("IsWindowVisible")
	peekMessage  = user32.NewProc("PeekMessageW")
	translate    = user32.NewProc("TranslateMessage")
	dispatch     = user32.NewProc("DispatchMessageW")
)

func wide(text string) *uint16 {
	ptr, _ := syscall.UTF16PtrFromString(text)
	return ptr
}

func appWindow(title string, processID int) uintptr {
	previous := uintptr(0)
	for {
		window, _, _ := findWindow.Call(0, previous, 0, uintptr(unsafe.Pointer(wide(title))))
		if window == 0 || processID == 0 {
			return window
		}
		var owner uint32
		windowOwner.Call(window, uintptr(unsafe.Pointer(&owner)))
		visible, _, _ := isVisible.Call(window)
		if owner == uint32(processID) && visible != 0 {
			return window
		}
		previous = window
	}
}

func desktopWindow(processID int) uintptr {
	if window := appWindow(appTitle, processID); window != 0 {
		return window
	}
	// Qt can append the application display name to the native title.
	return appWindow(appTitle+" - LeafCheck", processID)
}

func showStartup() uintptr {
	const (
		wsExAppWindow = 0x00040000
		wsCaptionMenu = 0x00C80000
		wsChildShown  = 0x50000000
	)
	dpi := uintptr(96)
	getDPI := user32.NewProc("GetDpiForSystem")
	if getDPI.Find() == nil {
		if value, _, _ := getDPI.Call(); value != 0 {
			dpi = value
		}
	}
	scale := func(size uintptr) uintptr { return size * dpi / 96 }
	width, height := scale(390), scale(130)
	screenW, _, _ := user32.NewProc("GetSystemMetrics").Call(0)
	screenH, _, _ := user32.NewProc("GetSystemMetrics").Call(1)
	window, _, _ := createWindow.Call(wsExAppWindow, uintptr(unsafe.Pointer(wide("STATIC"))),
		uintptr(unsafe.Pointer(wide(startupTitle))), wsCaptionMenu,
		(screenW-width)/2, (screenH-height)/2, width, height, 0, 0, 0, 0)
	if window == 0 {
		return 0
	}
	text, _, _ := createWindow.Call(0, uintptr(unsafe.Pointer(wide("STATIC"))),
		uintptr(unsafe.Pointer(wide("LeafCheck 앱 창을 여는 중입니다.\r\n잠시 기다리거나 이 창을 닫아 취소할 수 있습니다."))),
		wsChildShown, scale(19), scale(20), scale(335), scale(50), window, 0, 0, 0)
	font, _, _ := syscall.NewLazyDLL("gdi32.dll").NewProc("GetStockObject").Call(17)
	user32.NewProc("SendMessageW").Call(text, 0x0030, font, 1)
	showWindow.Call(window, 1)
	user32.NewProc("UpdateWindow").Call(window)
	return window
}

func processWindowMessages() {
	var message [6]uintptr // A Win64 MSG occupies 48 bytes.
	for {
		result, _, _ := peekMessage.Call(uintptr(unsafe.Pointer(&message[0])), 0, 0, 0, 1)
		if result == 0 {
			return
		}
		translate.Call(uintptr(unsafe.Pointer(&message[0])))
		dispatch.Call(uintptr(unsafe.Pointer(&message[0])))
	}
}

func openLog() *os.File {
	base, err := os.UserCacheDir()
	if err == nil {
		path := filepath.Join(base, "LeafCheck", "Logs")
		if os.MkdirAll(path, 0700) == nil {
			log, err := os.OpenFile(filepath.Join(path, "startup.log"), os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0600)
			if err == nil {
				return log
			}
		}
	}
	log, _ := os.CreateTemp("", "LeafCheck-startup-*.log")
	return log
}

func payloadHome(root string) (string, error) {
	name, err := os.ReadFile(filepath.Join(root, ".leafcheck-current"))
	if os.IsNotExist(err) {
		return root, nil // Existing installations place the runtime beside the launcher.
	}
	if err != nil {
		return "", err
	}
	value := strings.TrimSpace(string(name))
	suffix, valid := strings.CutPrefix(value, "app-")
	if !valid || len(suffix) == 0 || len(suffix) > 32 {
		return "", fmt.Errorf("설치 파일 위치 정보가 손상되었습니다. LeafCheck를 다시 설치해 주세요.")
	}
	for _, character := range suffix {
		if (character < '0' || character > '9') &&
			(character < 'a' || character > 'z') &&
			(character < 'A' || character > 'Z') {
			return "", fmt.Errorf("설치 파일 위치 정보가 손상되었습니다. LeafCheck를 다시 설치해 주세요.")
		}
	}
	return filepath.Join(root, value), nil
}

func launch() error {
	executable, err := os.Executable()
	if err != nil {
		return err
	}
	kernel := syscall.NewLazyDLL("kernel32.dll")
	handle, _, lastError := kernel.NewProc("CreateMutexW").Call(0, 0,
		uintptr(unsafe.Pointer(wide(`Local\LeafCheck.Running`))))
	if handle == 0 {
		return lastError
	}
	defer syscall.CloseHandle(syscall.Handle(handle))
	if lastError == syscall.ERROR_ALREADY_EXISTS {
		window := desktopWindow(0)
		if window == 0 {
			window = appWindow(startupTitle, 0)
		}
		if window != 0 {
			showWindow.Call(window, 9)
			foreground.Call(window)
			return nil
		}
		return fmt.Errorf("LeafCheck가 이미 실행 중입니다. 창이 보이지 않으면 작업 관리자에서 LeafCheck를 종료한 뒤 다시 열어 주세요.")
	}

	log := openLog()
	var output io.Writer = io.Discard
	failure := func(err error) error { return err }
	if log != nil {
		defer log.Close()
		output = log
		failure = func(err error) error {
			fmt.Fprintln(log, err)
			return fmt.Errorf("%w\n\n실행 기록: %s", err, log.Name())
		}
	}
	fmt.Fprintf(output, "LeafCheck start %s\n", time.Now().Format(time.RFC3339))
	root, err := payloadHome(filepath.Dir(executable))
	if err != nil {
		return failure(err)
	}
	for {
		restart, err := runDesktop(root, output)
		if err != nil {
			return failure(err)
		}
		if !restart {
			return nil
		}
		fmt.Fprintln(output, "Restarting with the selected runtime.")
	}
}

func runDesktop(root string, output io.Writer) (bool, error) {
	splash := showStartup()
	defer func() {
		if splash != 0 {
			destroy.Call(splash)
		}
	}()

	python := filepath.Join(root, "runtime", "pythonw.exe")
	plugins := filepath.Join(root, "runtime", "Lib", "site-packages", "PySide6", "plugins")
	cmd := exec.Command(python, "-I", "-B", "-u", filepath.Join(root, "desktop.py"))
	cmd.Dir = root
	cmd.Env = append(os.Environ(),
		"QT_PLUGIN_PATH="+plugins,
		"QT_QPA_PLATFORM_PLUGIN_PATH="+filepath.Join(plugins, "platforms"),
		"QT_QPA_PLATFORM=windows",
		"LEAFCHECK_MANAGED_LAUNCH=1",
		"KMP_AFFINITY=disabled",
		"OMP_NUM_THREADS=4",
		"OPENBLAS_NUM_THREADS=2")
	// pythonw.exe uses the GUI subsystem. STARTF_USESHOWWINDOW with SW_HIDE
	// can override Qt's first attempt to show its main window on Windows.
	cmd.Stdout, cmd.Stderr = output, output
	if err := cmd.Start(); err != nil {
		return false, fmt.Errorf("설치된 실행 환경을 시작할 수 없습니다. 설치 파일을 다시 실행해 주세요.\n%w", err)
	}
	user32.NewProc("AllowSetForegroundWindow").Call(uintptr(cmd.Process.Pid))
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	tick := time.NewTicker(50 * time.Millisecond)
	defer tick.Stop()
	timer := time.NewTimer(startupLimit)
	defer timer.Stop()
	for {
		select {
		case err := <-done:
			return false, fmt.Errorf("앱 창을 열기 전에 실행이 종료되었습니다 (%v).", err)
		case <-timer.C:
			cmd.Process.Kill()
			<-done
			return false, fmt.Errorf("45초 안에 앱 창이 열리지 않아 시작을 중단했습니다.")
		case <-tick.C:
			processWindowMessages()
			if splash != 0 {
				if alive, _, _ := isWindow.Call(splash); alive == 0 {
					cmd.Process.Kill()
					<-done
					fmt.Fprintln(output, "Startup cancelled.")
					splash = 0
					return false, nil
				}
			}
			if window := desktopWindow(cmd.Process.Pid); window != 0 {
				fmt.Fprintln(output, "App window shown.")
				showWindow.Call(window, 9)
				foreground.Call(window)
				if splash != 0 {
					destroy.Call(splash)
					splash = 0
				}
				if err := <-done; err != nil {
					var exitError *exec.ExitError
					if errors.As(err, &exitError) && exitError.ExitCode() == restartCode {
						return true, nil
					}
					return false, fmt.Errorf("LeafCheck 실행이 중단되었습니다 (%v).", err)
				}
				return false, nil
			}
		}
	}
}

func main() {
	runtime.LockOSThread()
	if err := launch(); err != nil {
		message := user32.NewProc("MessageBoxW")
		body := wide("LeafCheck 실행을 완료하지 못했습니다.\n\n" + strings.ReplaceAll(err.Error(), "\x00", ""))
		message.Call(0, uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(wide("LeafCheck"))), 0x10)
		os.Exit(1)
	}
}
