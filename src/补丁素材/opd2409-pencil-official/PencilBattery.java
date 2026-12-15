import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.BluetoothStatusCodes;
import android.content.Context;
import android.os.SystemClock;
import android.util.Log;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

final class PencilBattery extends BluetoothGattCallback {
    private static final String TAG = "OppoPencilFix";
    private static final UUID CONTROL = UUID.fromString("18092dbc-2a69-11ec-8d3d-0242ac130003");
    private static final UUID COMMAND = UUID.fromString("18093046-2a69-11ec-8d3d-0242ac130003");
    private static final UUID CCCD = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    private static final byte[] QUERY = {0x2c, 0x08, 0x01, 0x01};
    private static final UUID BATTERY_SERVICE = UUID.fromString("0000180f-0000-1000-8000-00805f9b34fb");
    private static final UUID BATTERY_LEVEL = UUID.fromString("00002a19-0000-1000-8000-00805f9b34fb");
    private static final Path DOCK_READY = Path.of("/dev/oppo_pencil/dock-ready");
    private final CountDownLatch done = new CountDownLatch(1);
    private boolean standard;
    private int level = -1;

    public static int read(Context context, BluetoothDevice device, String[] args) throws InterruptedException {
        String attachment = args.length > 1 ? args[1] : null;
        if (!isCurrentAttachment(attachment)) return 1;
        boolean standard = args.length > 2 && "standard".equals(args[2]);
        int level = readGatt(context, device, attachment, standard);
        if (level < 0 || level > 100 || !isCurrentAttachment(attachment)) return 1;
        Log.i(TAG, "Pencil 2 live battery via " + (standard ? "BLE" : "OPPO") + ": " + level);
        System.out.println("BatteryLevel=" + level);
        return 0;
    }

    private static int readGatt(Context context, BluetoothDevice device, String attachment, boolean standard) throws InterruptedException {
        PencilBattery callback = new PencilBattery();
        callback.standard = standard;
        BluetoothGatt gatt = device.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE);
        if (gatt == null) return -1;
        try {
            long deadline = SystemClock.elapsedRealtime() + (standard ? 3500 : 2000);
            while (isCurrentAttachment(attachment)) {
                long remaining = deadline - SystemClock.elapsedRealtime();
                if (remaining <= 0) break;
                if (callback.done.await(Math.min(remaining, 150), TimeUnit.MILLISECONDS)) return callback.level;
            }
            return -1;
        } finally {
            gatt.close();
        }
    }

    private static boolean isCurrentAttachment(String attachment) {
        if (attachment == null) return true;
        try {
            return attachment.equals(Files.readString(DOCK_READY).trim());
        } catch (IOException e) {
            return false;
        }
    }

    @Override public void onConnectionStateChange(BluetoothGatt gatt, int status, int state) {
        if (status != BluetoothGatt.GATT_SUCCESS || state != BluetoothProfile.STATE_CONNECTED
                || !gatt.discoverServices()) done.countDown();
    }

    @Override public void onServicesDiscovered(BluetoothGatt gatt, int status) {
        if (status != BluetoothGatt.GATT_SUCCESS) {
            done.countDown();
            return;
        }
        if (!standard) {
            BluetoothGattService control = gatt.getService(CONTROL);
            BluetoothGattCharacteristic command = control == null ? null : control.getCharacteristic(COMMAND);
            BluetoothGattDescriptor descriptor = command == null ? null : command.getDescriptor(CCCD);
            if (descriptor == null || !gatt.setCharacteristicNotification(command, true)
                    || gatt.writeDescriptor(descriptor, BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE)
                        != BluetoothStatusCodes.SUCCESS) done.countDown();
            return;
        }
        BluetoothGattService service = gatt.getService(BATTERY_SERVICE);
        BluetoothGattCharacteristic battery = service == null ? null : service.getCharacteristic(BATTERY_LEVEL);
        if (battery == null || !gatt.readCharacteristic(battery)) done.countDown();
    }

    @Override public void onDescriptorWrite(BluetoothGatt gatt, BluetoothGattDescriptor descriptor, int status) {
        BluetoothGattCharacteristic command = descriptor.getCharacteristic();
        if (status != BluetoothGatt.GATT_SUCCESS || !COMMAND.equals(command.getUuid())
                || gatt.writeCharacteristic(command, QUERY, command.getWriteType()) != BluetoothStatusCodes.SUCCESS)
            done.countDown();
    }

    @Override public void onCharacteristicWrite(BluetoothGatt gatt, BluetoothGattCharacteristic c, int status) {
        if (status != BluetoothGatt.GATT_SUCCESS) done.countDown();
    }

    // OPPO replies with the four query bytes followed by the state of charge.
    static int parseReply(byte[] value) {
        if (value.length < 5) return -1;
        for (int i = 0; i < QUERY.length; i++) {
            if (value[i] != QUERY[i]) return -1;
        }
        int percent = Byte.toUnsignedInt(value[4]);
        return percent <= 100 ? percent : -1;
    }

    @Override public void onCharacteristicChanged(BluetoothGatt gatt, BluetoothGattCharacteristic c, byte[] value) {
        if (standard || !COMMAND.equals(c.getUuid())) return;
        int percent = parseReply(value);
        if (percent < 0) return;
        level = percent;
        done.countDown();
    }

    @Override public void onCharacteristicRead(BluetoothGatt gatt, BluetoothGattCharacteristic characteristic,
                                               byte[] value, int status) {
        if (BATTERY_LEVEL.equals(characteristic.getUuid()) && status == BluetoothGatt.GATT_SUCCESS
                && value.length == 1 && Byte.toUnsignedInt(value[0]) <= 100) {
            level = Byte.toUnsignedInt(value[0]);
        }
        done.countDown();
    }
}
