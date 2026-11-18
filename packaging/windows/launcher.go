package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

func launch() error {
	executable, err := os.Executable()
	if err != nil {
		return err
	}
	root := filepath.Dir(executable)
	name, _ := syscall.UTF16PtrFromString(`Local\LeafCheck.Running`)
	createMutex := syscall.NewLazyDLL("kernel32.dll").NewProc("CreateMutexW")
	handle, _, err := createMutex.Call(0, 0, uintptr(unsafe.Pointer(name)))
	if handle == 0 {
		return err
	}
	defer syscall.CloseHandle(syscall.Handle(handle))

	runtime := filepath.Join(root, "runtime")
	cmd := exec.Command(filepath.Join(runtime, "pythonw.exe"), "-I", "-B", filepath.Join(root, "desktop.py"))
	cmd.Dir = root
	cmd.Env = append(os.Environ(),
		"QT_PLUGIN_PATH="+filepath.Join(runtime, "Lib", "site-packages", "PySide6", "plugins"),
		"QT_QPA_PLATFORM=windows")
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
	output, err := cmd.CombinedOutput()
	if err != nil {
		diagnostic := strings.TrimSpace(string(output))
		if len(diagnostic) > 1200 {
			diagnostic = diagnostic[len(diagnostic)-1200:]
		}
		if diagnostic == "" {
			return err
		}
		return fmt.Errorf("%w\n%s", err, diagnostic)
	}
	return nil
}

func main() {
	if err := launch(); err != nil {
		title, _ := syscall.UTF16PtrFromString("LeafCheck")
		body, _ := syscall.UTF16PtrFromString("LeafCheck를 열 수 없습니다.\n\n" + strings.ReplaceAll(err.Error(), "\x00", ""))
		message := syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW")
		message.Call(0, uintptr(unsafe.Pointer(body)), uintptr(unsafe.Pointer(title)), 0x10)
		os.Exit(1)
	}
}
