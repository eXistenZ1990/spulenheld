package de.spulenheld

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import dagger.hilt.android.qualifiers.ApplicationContext
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow

@Entity data class Profile(@PrimaryKey val key: String, val url: String, val user: String, val role: String, val encrypted: String)

@Entity data class Snapshot(@PrimaryKey val profile: String, val json: String)

@Entity data class Pending(@PrimaryKey(autoGenerate = true) val seq: Long = 0, val profile: String, val operation: String, val localId: Int, val json: String)

@Dao interface Store {
    @Query("SELECT * FROM Profile ORDER BY user,url")
    fun profiles(): Flow<List<Profile>>

    @Query("SELECT * FROM Profile")
    suspend fun accounts(): List<Profile>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun put(value: Profile)

    @Query("DELETE FROM Profile WHERE `key`=:key")
    suspend fun remove(key: String)

    @Query("SELECT * FROM Snapshot WHERE profile=:key")
    suspend fun snapshot(key: String): Snapshot?

    @Query("SELECT * FROM Snapshot WHERE profile=:key")
    fun observe(key: String): Flow<Snapshot?>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun cache(value: Snapshot)

    @Query("DELETE FROM Snapshot WHERE profile=:key")
    suspend fun clear(key: String)

    @Query("SELECT * FROM Pending WHERE profile=:key ORDER BY seq")
    suspend fun queue(key: String): List<Pending>

    @Query("SELECT count(*) FROM Pending WHERE profile=:key")
    fun count(key: String): Flow<Int>

    @Insert suspend fun append(value: Pending)

    @Query("DELETE FROM Pending WHERE seq=:id")
    suspend fun done(id: Long)

    @Query("DELETE FROM Pending WHERE profile=:key")
    suspend fun discard(key: String)

    @Query("UPDATE Pending SET localId=:id WHERE profile=:key AND localId=:old")
    suspend fun resolve(key: String, old: Int, id: Int)
}

@Database(entities = [Profile::class, Snapshot::class, Pending::class], version = 1)
abstract class Local : RoomDatabase() {
    abstract fun store(): Store
}

@Singleton class Storage @Inject constructor(@ApplicationContext context: Context) {
    val db = Room.databaseBuilder(context, Local::class.java, "spulenheld.db").build()
    val preferences = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private val alias = "spulenheld-profiles"
    private fun secret(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        return store.getKey(alias, null) as? SecretKey ?: KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
            init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        }.generateKey()
    }
    fun encrypt(key: String, token: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, secret())
        cipher.updateAAD(key.toByteArray())
        return Base64.encodeToString(cipher.iv + cipher.doFinal(token.toByteArray()), Base64.NO_WRAP)
    }
    fun token(p: Profile): String {
        val bytes = Base64.decode(p.encrypted, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, secret(), GCMParameterSpec(128, bytes, 0, 12))
        cipher.updateAAD(p.key.toByteArray())
        return String(cipher.doFinal(bytes, 12, bytes.size - 12))
    }
}
